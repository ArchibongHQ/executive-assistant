"""iCloud read-only adapter: Calendar, Contacts, Reminders.

Read-only by construction: this module exposes fetch methods only.
Credentials are named by env var, never stored as values in config,
files, or logs. The password is read from the environment at call
time and used only to build the auth header for that one request.

Two backends share one interface:
- FixtureBackend: local JSON data (tests, demo, offline development)
- CalDAVBackend: iCloud CalDAV/CardDAV over HTTPS (stdlib urllib)
"""
from __future__ import annotations

import base64
import json
import os
import re
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone


@dataclass
class Event:
    uid: str
    title: str
    start: str = ""          # ISO 8601, as supplied by source
    end: str = ""
    location: str = ""
    calendar: str = ""


@dataclass
class Contact:
    uid: str
    name: str
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)


@dataclass
class Reminder:
    uid: str
    title: str
    due: str = ""            # ISO 8601 or YYYY-MM-DD
    completed: bool = False
    list_name: str = ""


@dataclass
class ICloudConfig:
    """Config shape only. Env var NAMES, never credential values."""
    caldav_url: str = "https://caldav.icloud.com/"
    carddav_url: str = "https://contacts.icloud.com/"
    username_env: str = "EA_ICLOUD_USERNAME"        # Apple ID email
    app_password_env: str = "EA_ICLOUD_APP_PASSWORD"  # app-specific password
    read_only: bool = True

    def status(self) -> dict:
        missing = [n for n in (self.username_env, self.app_password_env)
                   if not os.environ.get(n)]
        if missing:
            return {"state": "not_connected", "missing_env": missing,
                    "connect": "set the named env vars via secure entry; "
                               "use an app-specific password, never the "
                               "account password"}
        return {"state": "configured", "read_only": self.read_only,
                "caldav_url": self.caldav_url, "carddav_url": self.carddav_url}


class ICloudAdapter:
    """Interface every backend implements. Fetch only; no writes exist."""

    def events(self, since: str = "", until: str = "") -> list[Event]:
        raise NotImplementedError

    def contacts(self) -> list[Contact]:
        raise NotImplementedError

    def reminders(self, include_completed: bool = False) -> list[Reminder]:
        raise NotImplementedError

    def status(self) -> dict:
        raise NotImplementedError

    def summary(self) -> dict:
        """Dashboard-shaped counts. Honest empty state, never invented."""
        st = self.status()
        if st["state"] != "configured" and st["state"] != "fixture":
            return {"state": st["state"], "events": None, "contacts": None,
                    "reminders_open": None, "connect": st.get("connect", "")}
        return {"state": st["state"], "events": len(self.events()),
                "contacts": len(self.contacts()),
                "reminders_open": len(self.reminders())}


class FixtureBackend(ICloudAdapter):
    """Local JSON fixture: {"events": [...], "contacts": [...],
    "reminders": [...]}. For tests and offline development."""

    def __init__(self, data: dict | None = None, path: str = ""):
        if path:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        data = data or {}
        self._events = [Event(**e) for e in data.get("events", [])]
        self._contacts = [Contact(**c) for c in data.get("contacts", [])]
        self._reminders = [Reminder(**r) for r in data.get("reminders", [])]

    def status(self) -> dict:
        return {"state": "fixture", "read_only": True}

    def events(self, since: str = "", until: str = "") -> list[Event]:
        out = [e for e in self._events
               if (not since or e.start >= since) and (not until or e.start <= until)]
        return sorted(out, key=lambda e: e.start)

    def contacts(self) -> list[Contact]:
        return sorted(self._contacts, key=lambda c: c.name.lower())

    def reminders(self, include_completed: bool = False) -> list[Reminder]:
        out = [r for r in self._reminders if include_completed or not r.completed]
        return sorted(out, key=lambda r: (r.due or "9999", r.title))


# --- Minimal iCalendar / vCard parsing (the CalDAV payload formats) ---

def _unfold(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        elif raw.strip():
            lines.append(raw.strip())
    return lines


def _blocks(text: str, kind: str) -> list[dict[str, str]]:
    blocks, cur = [], None
    for line in _unfold(text):
        if line == f"BEGIN:{kind}":
            cur = {}
        elif line == f"END:{kind}" and cur is not None:
            blocks.append(cur); cur = None
        elif cur is not None and ":" in line:
            key, value = line.split(":", 1)
            key = key.split(";")[0].upper()
            cur.setdefault(key, value)
            if key in ("EMAIL", "TEL"):
                cur.setdefault(key + "_ALL", "")
                cur[key + "_ALL"] += value + "\n"
    return blocks


def _ical_dt(value: str) -> str:
    value = value.strip()
    for fmt in ("%Y%m%dT%H%M%SZ", "%Y%m%dT%H%M%S", "%Y%m%d"):
        try:
            dt = datetime.strptime(value, fmt)
            if fmt.endswith("Z"):
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.date().isoformat() if fmt == "%Y%m%d" else dt.isoformat()
        except ValueError:
            continue
    return value


def parse_events(ical: str, calendar: str = "") -> list[Event]:
    return [Event(uid=b.get("UID", ""), title=b.get("SUMMARY", ""),
                  start=_ical_dt(b.get("DTSTART", "")),
                  end=_ical_dt(b.get("DTEND", "")),
                  location=b.get("LOCATION", ""), calendar=calendar)
            for b in _blocks(ical, "VEVENT")]


def parse_reminders(ical: str, list_name: str = "") -> list[Reminder]:
    return [Reminder(uid=b.get("UID", ""), title=b.get("SUMMARY", ""),
                     due=_ical_dt(b.get("DUE", "")),
                     completed=b.get("STATUS", "").upper() == "COMPLETED"
                     or "COMPLETED" in b,
                     list_name=list_name)
            for b in _blocks(ical, "VTODO")]


def parse_contacts(vcard: str) -> list[Contact]:
    out = []
    for b in _blocks(vcard, "VCARD"):
        emails = [e for e in b.get("EMAIL_ALL", "").split("\n") if e]
        phones = [p for p in b.get("TEL_ALL", "").split("\n") if p]
        out.append(Contact(uid=b.get("UID", ""), name=b.get("FN", ""),
                           emails=emails, phones=phones))
    return out


class CalDAVBackend(ICloudAdapter):
    """iCloud CalDAV/CardDAV, read-only REPORT/PROPFIND over HTTPS.

    Collection discovery (principal -> calendar-home-set -> collections)
    is deployment-specific; pass discovered collection URLs in. Until
    then status() reports not_connected honestly instead of guessing.
    """

    def __init__(self, config: ICloudConfig | None = None,
                 calendar_urls: list[str] | None = None,
                 reminder_urls: list[str] | None = None,
                 addressbook_url: str = ""):
        self.config = config or ICloudConfig()
        self.calendar_urls = calendar_urls or []
        self.reminder_urls = reminder_urls or []
        self.addressbook_url = addressbook_url

    def status(self) -> dict:
        st = self.config.status()
        if st["state"] == "configured" and not (
                self.calendar_urls or self.reminder_urls or self.addressbook_url):
            return {"state": "not_connected",
                    "connect": "credentials present; collection discovery "
                               "not run yet (see docs/PHASE2-ICLOUD-HEALTH.md)"}
        return st

    def _report(self, url: str, body: str) -> str:
        user = os.environ.get(self.config.username_env, "")
        secret = os.environ.get(self.config.app_password_env, "")
        if not user or not secret:
            raise RuntimeError("iCloud credentials not set in environment")
        auth = base64.b64encode(f"{user}:{secret}".encode()).decode()
        req = urllib.request.Request(
            url, data=body.encode(), method="REPORT",
            headers={"Depth": "1", "Content-Type": "application/xml",
                     "Authorization": f"Basic {auth}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode("utf-8", "replace")

    @staticmethod
    def _payloads(xml_text: str) -> list[str]:
        # calendar-data / address-data bodies inside the multistatus reply
        return re.findall(r"<[^>]*?(?:calendar-data|address-data)[^>]*>"
                          r"(.*?)</[^>]*?(?:calendar-data|address-data)>",
                          xml_text, re.S)

    def events(self, since: str = "", until: str = "") -> list[Event]:
        body = ('<?xml version="1.0"?><c:calendar-query '
                'xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                '<d:prop><c:calendar-data/></d:prop>'
                '<c:filter><c:comp-filter name="VCALENDAR">'
                '<c:comp-filter name="VEVENT"/></c:comp-filter></c:filter>'
                '</c:calendar-query>')
        out: list[Event] = []
        for url in self.calendar_urls:
            for payload in self._payloads(self._report(url, body)):
                out += parse_events(payload)
        return sorted((e for e in out
                       if (not since or e.start >= since)
                       and (not until or e.start <= until)),
                      key=lambda e: e.start)

    def reminders(self, include_completed: bool = False) -> list[Reminder]:
        body = ('<?xml version="1.0"?><c:calendar-query '
                'xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                '<d:prop><c:calendar-data/></d:prop>'
                '<c:filter><c:comp-filter name="VCALENDAR">'
                '<c:comp-filter name="VTODO"/></c:comp-filter></c:filter>'
                '</c:calendar-query>')
        out: list[Reminder] = []
        for url in self.reminder_urls:
            for payload in self._payloads(self._report(url, body)):
                out += parse_reminders(payload)
        return sorted((r for r in out if include_completed or not r.completed),
                      key=lambda r: (r.due or "9999", r.title))

    def contacts(self) -> list[Contact]:
        if not self.addressbook_url:
            return []
        body = ('<?xml version="1.0"?><c:addressbook-query '
                'xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:carddav">'
                '<d:prop><c:address-data/></d:prop></c:addressbook-query>')
        out: list[Contact] = []
        for payload in self._payloads(self._report(self.addressbook_url, body)):
            out += parse_contacts(payload)
        return sorted(out, key=lambda c: c.name.lower())


def to_json(items: list) -> str:
    return json.dumps([asdict(i) for i in items], indent=2)


if __name__ == "__main__":
    demo = FixtureBackend({"events": [{"uid": "e1", "title": "Dentist",
                                       "start": "2026-12-20T09:00:00"}],
                           "reminders": [{"uid": "r1", "title": "Renew permit",
                                          "due": "2027-01-05"}]})
    print(json.dumps(demo.summary(), indent=2))
    print(json.dumps(ICloudConfig().status(), indent=2))
