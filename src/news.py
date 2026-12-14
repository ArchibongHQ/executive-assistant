"""News ticker: Nigerian + global headlines, fully customisable.

Deterministic core: settings validation, RSS/Atom parsing, dedupe,
keyword/source filtering, ranking, ticker payload for the dashboard.
Fetching is a thin stdlib wrapper; everything else is pure and tested
offline with fixture feeds. No model needed; no personal data.
"""
from __future__ import annotations

import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

LOCATIONS = ["nigeria", "lagos", "abuja", "rivers", "cross-river",
             "africa", "global"]
NEWS_TYPES = ["politics", "business", "tech", "sports",
              "entertainment", "health", "world", "general"]
SPEED_PRESETS = {"slow": 30, "normal": 60, "fast": 120, "very_fast": 200}  # px/sec

# Public RSS registry: (location, type) -> [(source, url, verified)]
# verified=True only for long-stable, well-known public feed endpoints.
# Everything else is marked honestly and must be checked before reliance.
FEED_REGISTRY: dict[tuple[str, str], list[tuple[str, str, bool]]] = {
    ("global", "world"): [
        ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml", True),
        ("Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml", True),
    ],
    ("global", "general"): [
        ("BBC Top Stories", "https://feeds.bbci.co.uk/news/rss.xml", True),
    ],
    ("global", "business"): [
        ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", True),
    ],
    ("global", "tech"): [
        ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml", True),
    ],
    ("global", "sports"): [
        ("BBC Sport", "https://feeds.bbci.co.uk/sport/rss.xml", True),
    ],
    ("global", "entertainment"): [
        ("BBC Entertainment", "https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml", True),
    ],
    ("global", "health"): [
        ("BBC Health", "https://feeds.bbci.co.uk/news/health/rss.xml", True),
    ],
    ("africa", "general"): [
        ("BBC Africa", "https://feeds.bbci.co.uk/news/world/africa/rss.xml", True),
        ("AllAfrica", "https://allafrica.com/tools/headlines/rdf/latest/headlines.rdf", False),
    ],
    ("nigeria", "general"): [
        ("Premium Times", "https://www.premiumtimesng.com/feed", False),
        ("Punch", "https://punchng.com/feed/", False),
        ("Vanguard", "https://www.vanguardngr.com/feed/", False),
        ("Channels TV", "https://www.channelstv.com/feed/", False),
        ("Daily Trust", "https://dailytrust.com/feed/", False),
        ("The Guardian Nigeria", "https://guardian.ng/feed/", False),
    ],
    ("nigeria", "politics"): [
        ("Premium Times Politics", "https://www.premiumtimesng.com/category/news/politics/feed", False),
    ],
    ("nigeria", "business"): [
        ("Nairametrics", "https://nairametrics.com/feed/", False),
        ("BusinessDay", "https://businessday.ng/feed/", False),
    ],
    ("nigeria", "sports"): [
        ("Complete Sports", "https://www.completesports.com/feed/", False),
    ],
    ("lagos", "general"): [
        ("Premium Times", "https://www.premiumtimesng.com/feed", False),
    ],
    ("abuja", "general"): [
        ("Daily Trust", "https://dailytrust.com/feed/", False),
    ],
    ("rivers", "general"): [
        ("The Tide", "https://www.thetidenewsonline.com/feed/", False),
    ],
    ("cross-river", "general"): [
        ("CrossRiverWatch", "https://crossriverwatch.com/feed/", False),
    ],
}

BREAKING_WORDS = ("breaking", "urgent", "just in", "alert", "developing")


@dataclass
class TickerSettings:
    locations: list[str] = field(default_factory=lambda: ["nigeria", "global"])
    custom_locations: list[str] = field(default_factory=list)  # free-text place names
    news_types: list[str] = field(default_factory=lambda: ["general", "politics", "business"])
    speed: str = "normal"                 # slow|normal|fast|very_fast
    speed_px_per_sec: int | None = None   # overrides preset when set
    pause_on_hover: bool = True
    include_keywords: list[str] = field(default_factory=list)  # headline must match one (if set)
    exclude_keywords: list[str] = field(default_factory=list)
    sources_allow: list[str] = field(default_factory=list)     # if set, only these sources
    sources_block: list[str] = field(default_factory=list)
    max_headlines: int = 30
    refresh_minutes: int = 15
    language: str = "en"
    breaking_only: bool = False
    show_source: bool = True
    show_time: bool = True
    direction: str = "left"               # left|right
    custom_feeds: list[dict] = field(default_factory=list)  # {source,url,location,type}

    def validate(self) -> list[str]:
        errors = []
        for loc in self.locations:
            if loc not in LOCATIONS:
                errors.append(f"unknown location {loc!r} (use custom_locations for free text)")
        for t in self.news_types:
            if t not in NEWS_TYPES:
                errors.append(f"unknown news type {t!r}")
        if self.speed not in SPEED_PRESETS:
            errors.append(f"speed must be one of {sorted(SPEED_PRESETS)}")
        if self.speed_px_per_sec is not None and not (5 <= self.speed_px_per_sec <= 500):
            errors.append("speed_px_per_sec must be 5..500")
        if not (1 <= self.max_headlines <= 200):
            errors.append("max_headlines must be 1..200")
        if not (1 <= self.refresh_minutes <= 1440):
            errors.append("refresh_minutes must be 1..1440")
        if self.direction not in ("left", "right"):
            errors.append("direction must be left or right")
        if not re.fullmatch(r"[a-z]{2}(-[A-Z]{2})?", self.language or ""):
            errors.append("language must look like 'en' or 'en-NG'")
        for f in self.custom_feeds:
            if not str(f.get("url", "")).startswith(("http://", "https://")):
                errors.append(f"custom feed {f.get('source')!r} needs an http(s) url")
        return errors

    @property
    def px_per_sec(self) -> int:
        return self.speed_px_per_sec or SPEED_PRESETS[self.speed]

    def feeds(self) -> list[dict]:
        """Resolved feed list for these settings, deduped by URL."""
        out, seen = [], set()
        for loc in self.locations:
            for t in self.news_types:
                for source, url, verified in FEED_REGISTRY.get((loc, t), []):
                    if url not in seen:
                        seen.add(url)
                        out.append({"source": source, "url": url, "location": loc,
                                    "type": t, "verified": verified})
        for f in self.custom_feeds:
            if f["url"] not in seen:
                seen.add(f["url"])
                out.append({"source": f.get("source", "custom"), "url": f["url"],
                            "location": f.get("location", "custom"),
                            "type": f.get("type", "general"), "verified": False})
        return out

    def to_dict(self) -> dict:
        d = asdict(self)
        d["px_per_sec"] = self.px_per_sec
        return d


@dataclass
class Headline:
    title: str
    link: str
    source: str
    location: str
    type: str
    published: str | None = None   # ISO 8601 UTC
    summary: str = ""

    @property
    def breaking(self) -> bool:
        return any(w in self.title.lower() for w in BREAKING_WORDS)


def _text(el, *tags) -> str:
    for tag in tags:
        child = el.find(tag, {"a": "http://www.w3.org/2005/Atom"})
        if child is not None and child.text:
            return child.text.strip()
    return ""


def _parse_date(raw: str) -> str | None:
    if not raw:
        return None
    try:
        return parsedate_to_datetime(raw).astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError):
        pass
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc).isoformat()
    except ValueError:
        return None


def parse_feed(xml_text: str, source: str, location: str, type_: str) -> list[Headline]:
    """Parse RSS 2.0 or Atom. Bad XML returns [] — a dead feed never kills the ticker."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    items = root.findall(".//item")
    ns = {"a": "http://www.w3.org/2005/Atom"}
    entries = root.findall(".//a:entry", ns)
    out = []
    for it in items:
        title = _text(it, "title")
        if not title:
            continue
        out.append(Headline(title, _text(it, "link"), source, location, type_,
                            _parse_date(_text(it, "pubDate", "date")),
                            re.sub(r"<[^>]+>", "", _text(it, "description"))[:300]))
    for e in entries:
        title = _text(e, "a:title")
        if not title:
            continue
        link_el = e.find("a:link", ns)
        link = link_el.get("href", "") if link_el is not None else ""
        out.append(Headline(title, link, source, location, type_,
                            _parse_date(_text(e, "a:updated", "a:published")),
                            re.sub(r"<[^>]+>", "", _text(e, "a:summary"))[:300]))
    return out


def _norm(title: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", title.lower()).strip()


def apply_filters(headlines: list[Headline], s: TickerSettings) -> list[Headline]:
    inc = [k.lower() for k in s.include_keywords]
    exc = [k.lower() for k in s.exclude_keywords]
    allow = {x.lower() for x in s.sources_allow}
    block = {x.lower() for x in s.sources_block}
    kept, seen = [], set()
    for h in headlines:
        key = _norm(h.title)
        if key in seen:                       # dedupe same story across feeds
            continue
        seen.add(key)
        text = (h.title + " " + h.summary).lower()
        if inc and not any(k in text for k in inc):
            continue
        if any(k in text for k in exc):
            continue
        if allow and h.source.lower() not in allow:
            continue
        if h.source.lower() in block:
            continue
        if s.breaking_only and not h.breaking:
            continue
        kept.append(h)
    return kept


def rank(headlines: list[Headline], s: TickerSettings) -> list[Headline]:
    """Breaking first, then newest, then Nigeria before global on ties."""
    loc_rank = {loc: i for i, loc in enumerate(s.locations)}
    def key(h: Headline):
        return (0 if h.breaking else 1,
                -(datetime.fromisoformat(h.published).timestamp() if h.published else 0),
                loc_rank.get(h.location, 99))
    return sorted(headlines, key=key)[: s.max_headlines]


def ticker_payload(headlines: list[Headline], s: TickerSettings) -> dict:
    """JSON the dashboard ticker renders. Settings echoed for the UI."""
    ranked = rank(apply_filters(headlines, s), s)
    return {
        "settings": s.to_dict(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(ranked),
        "headlines": [{**asdict(h), "breaking": h.breaking} for h in ranked],
        "empty": not ranked,
        "empty_message": None if ranked else
            "No headlines match your ticker settings. Widen locations/types or clear filters.",
    }


def fetch_headlines(s: TickerSettings, timeout: int = 15) -> list[Headline]:
    """Live fetch (network). Per-feed failures are skipped, never fatal."""
    out = []
    for feed in s.feeds():
        try:
            req = urllib.request.Request(feed["url"],
                                         headers={"User-Agent": "executive-assistant-ticker/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                xml = r.read().decode("utf-8", "replace")
            out += parse_feed(xml, feed["source"], feed["location"], feed["type"])
        except Exception:
            continue
    return out


if __name__ == "__main__":  # pragma: no cover
    settings = TickerSettings()
    print(json.dumps(ticker_payload(fetch_headlines(settings), settings), indent=2))
