import os, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
from icloud import (CalDAVBackend, FixtureBackend, ICloudConfig,
                    parse_contacts, parse_events, parse_reminders)

FIXTURE = {
    "events": [{"uid": "e2", "title": "Flight", "start": "2026-12-22T08:00:00"},
               {"uid": "e1", "title": "Dentist", "start": "2026-12-20T09:00:00"}],
    "contacts": [{"uid": "c1", "name": "Ada Example",
                  "emails": ["ada@example.com"], "phones": ["+10000000000"]}],
    "reminders": [{"uid": "r1", "title": "Renew permit", "due": "2027-01-05"},
                  {"uid": "r2", "title": "Done thing", "completed": True}],
}

def test_fixture_events_sorted_and_filtered():
    b = FixtureBackend(FIXTURE)
    assert [e.uid for e in b.events()] == ["e1", "e2"]
    assert [e.uid for e in b.events(since="2026-12-21")] == ["e2"]

def test_fixture_reminders_hide_completed():
    b = FixtureBackend(FIXTURE)
    assert [r.uid for r in b.reminders()] == ["r1"]
    assert len(b.reminders(include_completed=True)) == 2

def test_fixture_summary_counts():
    s = FixtureBackend(FIXTURE).summary()
    assert s == {"state": "fixture", "events": 2, "contacts": 1,
                 "reminders_open": 1}

def test_config_names_env_never_values():
    cfg = ICloudConfig()
    os.environ.pop(cfg.username_env, None)
    os.environ.pop(cfg.app_password_env, None)
    st = cfg.status()
    assert st["state"] == "not_connected"
    assert cfg.username_env in st["missing_env"]
    assert not hasattr(cfg, "password") and not hasattr(cfg, "username")

def test_caldav_unconfigured_is_honest_empty():
    b = CalDAVBackend()
    s = b.summary()
    assert s["state"] == "not_connected" and s["events"] is None

def test_parse_ical_event_and_todo():
    ical = ("BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:e9\r\n"
            "SUMMARY:Team call\r\nDTSTART:20261220T090000Z\r\n"
            "DTEND:20261220T100000Z\r\nLOCATION:Office\r\nEND:VEVENT\r\n"
            "BEGIN:VTODO\r\nUID:r9\r\nSUMMARY:Pay dues\r\n"
            "DUE;VALUE=DATE:20270105\r\nSTATUS:NEEDS-ACTION\r\n"
            "END:VTODO\r\nEND:VCALENDAR")
    ev = parse_events(ical)
    assert ev[0].title == "Team call" and ev[0].start.startswith("2026-12-20T09:00")
    rem = parse_reminders(ical)
    assert rem[0].due == "2027-01-05" and not rem[0].completed

def test_parse_vcard_multiple_emails():
    card = ("BEGIN:VCARD\nVERSION:3.0\nUID:c9\nFN:Ada Example\n"
            "EMAIL:ada@example.com\nEMAIL:ada@work.example\n"
            "TEL:+10000000000\nEND:VCARD")
    c = parse_contacts(card)[0]
    assert c.name == "Ada Example" and len(c.emails) == 2

def test_no_write_methods_exist():
    b = FixtureBackend(FIXTURE)
    for name in ("create_event", "delete_event", "update_contact",
                 "complete_reminder", "put", "post", "delete"):
        assert not hasattr(b, name), name

if __name__ == "__main__":
    for n in sorted(dir()):
        if n.startswith("test_"):
            globals()[n](); print(n, "PASS")
