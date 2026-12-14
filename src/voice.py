"""Voice assistant for notifications.

Stdlib only. This module never plays audio and never touches the network:
it validates settings, queues announcements, and builds safe payloads /
argument lists for a caller (desktop shell, dashboard, or agent) to execute.

Backends
--------
- ``system``   : OS text-to-speech command builders (macOS ``say``,
                 Linux ``espeak-ng``, Windows PowerShell SAPI). Commands are
                 returned as argv lists; announcement text is always a
                 single argv element or passed via stdin, never interpolated
                 into a shell string.
- ``openai_tts``: any OpenAI-compatible ``/audio/speech`` endpoint. Only the
                 *name* of the environment variable holding the API key is
                 stored in config; the key itself never lives here.
- ``browser``  : a JSON-serialisable payload for the Web Speech API
                 (``speechSynthesis``) in the dashboard.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, time as dtime, timedelta
from enum import IntEnum
from typing import Callable, Iterable, Optional

# --------------------------------------------------------------------------
# Vocabulary
# --------------------------------------------------------------------------

CATEGORIES = ("approval", "deadline", "health", "money", "news", "system", "general")
BACKENDS = ("system", "openai_tts", "browser")
LANGUAGES = ("en", "en-US", "en-GB", "en-NG", "fr", "es", "de", "pt", "ar", "yo", "ig", "ha")

# Words per minute bounds shared by most engines; clamped, never trusted raw.
RATE_MIN, RATE_MAX, RATE_DEFAULT = 80, 400, 175
VOLUME_MIN, VOLUME_MAX = 0.0, 1.0
MAX_TEXT_CHARS = 500          # spoken text cap; longer text is truncated
DEDUPE_WINDOW_SECONDS = 300   # identical announcements inside 5 min collapse


class Priority(IntEnum):
    LOW = 10
    NORMAL = 50
    HIGH = 80
    URGENT = 100


# Categories that may break quiet hours when priority is URGENT.
QUIET_HOURS_BYPASS = ("approval", "deadline", "system")


def _parse_hhmm(value: str) -> dtime:
    """Parse 'HH:MM' strictly; raise ValueError otherwise."""
    if not isinstance(value, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
        raise ValueError(f"expected HH:MM (24h), got {value!r}")
    hour, minute = value.split(":")
    return dtime(int(hour), int(minute))


def clean_text(text: str) -> str:
    """Normalise announcement text for speech: collapse whitespace, strip
    control characters, cap length. Returns '' for empty input."""
    if not isinstance(text, str):
        raise TypeError("announcement text must be a string")
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > MAX_TEXT_CHARS:
        text = text[: MAX_TEXT_CHARS - 1].rstrip() + "…"
    return text


# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------

@dataclass
class NotificationVoice:
    """User-configurable voice settings. All fields validated on construction
    and on ``update()``; invalid values raise ValueError, nothing is silently
    coerced except rate/volume clamping (documented, deterministic)."""

    enabled: bool = False                    # opt-in; silent until turned on
    backend: str = "browser"                 # system | openai_tts | browser
    voice: str = ""                          # engine voice name; '' = default
    rate: int = RATE_DEFAULT                 # words per minute
    volume: float = 1.0                      # 0.0 .. 1.0
    pitch: float = 1.0                       # 0.5 .. 2.0 (browser/SAPI)
    language: str = "en"
    categories: tuple = CATEGORIES           # categories allowed to speak
    quiet_hours: Optional[tuple] = None      # ("22:00", "07:00") local, or None
    # OpenAI-compatible TTS (used only when backend == "openai_tts")
    tts_base_url: str = "https://api.openai.com/v1"
    tts_model: str = "tts-1"
    tts_api_key_env: str = "OPENAI_API_KEY"  # env var NAME only, never the key

    def __post_init__(self):
        self.validate()

    # -- validation -------------------------------------------------------
    def validate(self) -> None:
        if self.backend not in BACKENDS:
            raise ValueError(f"backend must be one of {BACKENDS}, got {self.backend!r}")
        if not isinstance(self.voice, str) or len(self.voice) > 80:
            raise ValueError("voice must be a short string ('' for engine default)")
        if re.search(r"[\x00-\x1f\x7f;|&$`\\'\"]", self.voice):
            raise ValueError("voice name contains unsafe characters")
        self.rate = max(RATE_MIN, min(RATE_MAX, int(self.rate)))
        self.volume = max(VOLUME_MIN, min(VOLUME_MAX, float(self.volume)))
        self.pitch = max(0.5, min(2.0, float(self.pitch)))
        if self.language not in LANGUAGES:
            raise ValueError(f"language must be one of {LANGUAGES}, got {self.language!r}")
        cats = tuple(self.categories)
        unknown = [c for c in cats if c not in CATEGORIES]
        if unknown:
            raise ValueError(f"unknown categories {unknown}; allowed: {CATEGORIES}")
        self.categories = cats
        if self.quiet_hours is not None:
            start, end = self.quiet_hours
            _parse_hhmm(start); _parse_hhmm(end)
            if start == end:
                raise ValueError("quiet_hours start and end must differ")
            self.quiet_hours = (start, end)
        if not re.fullmatch(r"[A-Z_][A-Z0-9_]*", self.tts_api_key_env or ""):
            raise ValueError("tts_api_key_env must be an environment variable NAME")
        if not self.tts_base_url.startswith(("https://", "http://localhost", "http://127.0.0.1")):
            raise ValueError("tts_base_url must be https (or localhost for local engines)")

    def update(self, **changes) -> "NotificationVoice":
        """Apply validated changes in place; unknown keys raise."""
        known = {f for f in self.__dataclass_fields__}
        unknown = set(changes) - known
        if unknown:
            raise ValueError(f"unknown settings: {sorted(unknown)}")
        backup = asdict(self)
        for key, value in changes.items():
            setattr(self, key, value)
        try:
            self.validate()
        except ValueError:
            for key, value in backup.items():
                setattr(self, key, value)
            raise
        return self

    def to_dict(self) -> dict:
        data = asdict(self)
        data["categories"] = list(self.categories)
        data["quiet_hours"] = list(self.quiet_hours) if self.quiet_hours else None
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "NotificationVoice":
        data = dict(data or {})
        if "categories" in data:
            data["categories"] = tuple(data["categories"])
        if data.get("quiet_hours"):
            data["quiet_hours"] = tuple(data["quiet_hours"])
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})

    # -- quiet hours ------------------------------------------------------
    def in_quiet_hours(self, when: datetime) -> bool:
        if not self.quiet_hours:
            return False
        start, end = (_parse_hhmm(s) for s in self.quiet_hours)
        now = when.time().replace(second=0, microsecond=0)
        if start < end:                      # same-day window, e.g. 13:00-14:00
            return start <= now < end
        return now >= start or now < end    # overnight, e.g. 22:00-07:00

    def quiet_hours_end(self, when: datetime) -> Optional[datetime]:
        """Datetime at which the current quiet window ends (None if not in one)."""
        if not self.in_quiet_hours(when):
            return None
        _, end = (_parse_hhmm(s) for s in self.quiet_hours)
        candidate = datetime.combine(when.date(), end, tzinfo=when.tzinfo)
        if candidate <= when:
            candidate += timedelta(days=1)
        return candidate


# --------------------------------------------------------------------------
# Announcements + queue
# --------------------------------------------------------------------------

@dataclass
class Announcement:
    text: str
    category: str = "general"
    priority: Priority = Priority.NORMAL
    created_at: float = field(default_factory=time.time)
    not_before: float = 0.0                  # epoch; quiet-hours defer target
    id: str = ""

    def __post_init__(self):
        self.text = clean_text(self.text)
        if not self.text:
            raise ValueError("announcement text is empty")
        if self.category not in CATEGORIES:
            raise ValueError(f"category must be one of {CATEGORIES}")
        self.priority = Priority(self.priority)
        if not self.id:
            digest = hashlib.sha256(
                f"{self.category}\0{self.text.lower()}".encode()).hexdigest()[:12]
            self.id = f"voice-{digest}"

    @property
    def dedupe_key(self) -> str:
        return f"{self.category}:{self.text.lower()}"


class SpeakQueue:
    """Priority queue with dedupe and quiet-hours deferral.

    Ordering: highest priority first, then oldest first (FIFO within a band).
    Identical (category, text) announcements inside the dedupe window are
    collapsed to one. During quiet hours, non-urgent items are deferred to
    the end of the window instead of being dropped; URGENT items in
    QUIET_HOURS_BYPASS categories still speak.
    """

    def __init__(self, settings: NotificationVoice,
                 clock: Callable[[], datetime] = datetime.now,
                 dedupe_window: float = DEDUPE_WINDOW_SECONDS):
        self.settings = settings
        self.clock = clock
        self.dedupe_window = dedupe_window
        self._items: list[Announcement] = []
        self._seen: dict[str, float] = {}    # dedupe_key -> epoch last queued

    def __len__(self) -> int:
        return len(self._items)

    def enqueue(self, text: str, category: str = "general",
                priority: Priority = Priority.NORMAL) -> Optional[Announcement]:
        """Queue an announcement. Returns it, or None if suppressed
        (voice disabled, category not allowed, or duplicate)."""
        if not self.settings.enabled or category not in self.settings.categories:
            return None
        item = Announcement(text=text, category=category, priority=priority,
                            created_at=self.clock().timestamp())
        last = self._seen.get(item.dedupe_key)
        if last is not None and item.created_at - last < self.dedupe_window:
            return None
        now = self.clock()
        if (self.settings.in_quiet_hours(now)
                and not (item.priority >= Priority.URGENT
                         and category in QUIET_HOURS_BYPASS)):
            end = self.settings.quiet_hours_end(now)
            item.not_before = end.timestamp() if end else 0.0
        self._seen[item.dedupe_key] = item.created_at
        self._items.append(item)
        return item

    def ready(self) -> list[Announcement]:
        """Due items in speak order (does not remove them)."""
        now_ts = self.clock().timestamp()
        due = [i for i in self._items if i.not_before <= now_ts]
        return sorted(due, key=lambda i: (-i.priority, i.created_at))

    def deferred(self) -> list[Announcement]:
        now_ts = self.clock().timestamp()
        return [i for i in self._items if i.not_before > now_ts]

    def pop_next(self) -> Optional[Announcement]:
        """Remove and return the next item to speak, or None."""
        due = self.ready()
        if not due:
            return None
        item = due[0]
        self._items.remove(item)
        return item

    def drain(self) -> list[Announcement]:
        """Remove and return every due item in speak order."""
        due = self.ready()
        for item in due:
            self._items.remove(item)
        return due

    def clear(self) -> int:
        count = len(self._items)
        self._items.clear()
        return count


# --------------------------------------------------------------------------
# Announcement templates
# --------------------------------------------------------------------------

def _require(mapping: dict, *keys: str) -> None:
    missing = [k for k in keys if not str(mapping.get(k, "")).strip()]
    if missing:
        raise ValueError(f"template missing fields: {missing}")


def approval_template(data: dict) -> tuple[str, Priority]:
    """data: title, optional count. -> (text, priority)"""
    _require(data, "title")
    count = int(data.get("count", 1))
    if count > 1:
        return (f"{count} items need your approval. First: {data['title']}.",
                Priority.HIGH)
    return f"Approval needed: {data['title']}.", Priority.HIGH


def deadline_template(data: dict) -> tuple[str, Priority]:
    """data: title, when (human string), optional urgent flag."""
    _require(data, "title", "when")
    urgent = bool(data.get("urgent"))
    lead = "Urgent deadline" if urgent else "Deadline reminder"
    return (f"{lead}: {data['title']}, {data['when']}.",
            Priority.URGENT if urgent else Priority.HIGH)


def health_template(data: dict) -> tuple[str, Priority]:
    """data: summary. Spoken only if the user enabled the health category."""
    _require(data, "summary")
    return f"Health update: {data['summary']}.", Priority.LOW


def money_template(data: dict) -> tuple[str, Priority]:
    """data: summary, optional alert flag. Amounts arrive pre-formatted by the
    caller; this module never computes or rounds money."""
    _require(data, "summary")
    alert = bool(data.get("alert"))
    lead = "Money alert" if alert else "Money update"
    return (f"{lead}: {data['summary']}.",
            Priority.HIGH if alert else Priority.NORMAL)


def news_template(data: dict) -> tuple[str, Priority]:
    """data: headlines (list of strings), optional source."""
    headlines = [clean_text(h) for h in data.get("headlines", []) if clean_text(h)]
    if not headlines:
        raise ValueError("template missing fields: ['headlines']")
    source = f" from {data['source']}" if data.get("source") else ""
    joined = ". ".join(headlines[:3])
    return f"Top headlines{source}: {joined}.", Priority.LOW


TEMPLATES: dict[str, Callable[[dict], tuple[str, Priority]]] = {
    "approval": approval_template,
    "deadline": deadline_template,
    "health": health_template,
    "money": money_template,
    "news": news_template,
}


def announce(queue: SpeakQueue, category: str, data: dict) -> Optional[Announcement]:
    """Render a category template and enqueue it. Categories without a
    template fall back to data['text'] at NORMAL priority."""
    if category in TEMPLATES:
        text, priority = TEMPLATES[category](data)
    else:
        _require(data, "text")
        text, priority = data["text"], Priority.NORMAL
    return queue.enqueue(text, category=category, priority=priority)


# --------------------------------------------------------------------------
# TTS backends — payload / argv builders only, no execution, no network
# --------------------------------------------------------------------------

def browser_payload(item: Announcement, settings: NotificationVoice) -> dict:
    """Payload for dashboard JS: ``new SpeechSynthesisUtterance(...)`` fields.
    Rate converts wpm to the Web Speech multiplier (175 wpm ~= 1.0)."""
    return {
        "backend": "browser",
        "text": item.text,
        "lang": settings.language,
        "voice": settings.voice or None,
        "rate": round(settings.rate / RATE_DEFAULT, 2),
        "pitch": settings.pitch,
        "volume": settings.volume,
        "category": item.category,
        "priority": int(item.priority),
        "id": item.id,
    }


def openai_tts_request(item: Announcement, settings: NotificationVoice) -> dict:
    """Request description for an OpenAI-compatible /audio/speech endpoint.
    The caller reads the key from the named env var at call time and adds the
    Authorization header; the key is never stored in settings or payloads."""
    return {
        "backend": "openai_tts",
        "method": "POST",
        "url": settings.tts_base_url.rstrip("/") + "/audio/speech",
        "api_key_env": settings.tts_api_key_env,
        "json": {
            "model": settings.tts_model,
            "input": item.text,
            "voice": settings.voice or "alloy",
            "response_format": "mp3",
            "speed": round(settings.rate / RATE_DEFAULT, 2),
        },
        "category": item.category,
        "priority": int(item.priority),
        "id": item.id,
    }


def system_command(item: Announcement, settings: NotificationVoice,
                   platform: str) -> dict:
    """Argv builder for OS TTS. ``platform``: 'darwin' | 'linux' | 'win32'.

    Returns {"argv": [...], "stdin": str|None}. Announcement text is a single
    argv element (macOS/Linux) or stdin (Windows), so quotes, semicolons or
    $(...) in the text can never become shell syntax. Callers must execute
    with shell=False.
    """
    text = item.text
    if platform == "darwin":
        argv = ["say", "-r", str(settings.rate)]
        if settings.voice:
            argv += ["-v", settings.voice]
        argv.append(text)
        return {"argv": argv, "stdin": None}
    if platform == "linux":
        argv = ["espeak-ng", "-s", str(settings.rate),
                "-a", str(int(settings.volume * 200)),
                "-v", settings.voice or settings.language]
        argv.append(text)
        return {"argv": argv, "stdin": None}
    if platform == "win32":
        # Fixed script; text arrives on stdin, voice/rate are validated values
        # passed as separate parameters, never string-interpolated.
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "if ($args[0]) { $s.SelectVoice($args[0]) }; "
            "$s.Rate = [int]$args[1]; $s.Volume = [int]$args[2]; "
            "$s.Speak([Console]::In.ReadToEnd())"
        )
        sapi_rate = max(-10, min(10, round((settings.rate - RATE_DEFAULT) / 25)))
        argv = ["powershell", "-NoProfile", "-NonInteractive", "-Command", script,
                settings.voice, str(sapi_rate), str(int(settings.volume * 100))]
        return {"argv": argv, "stdin": text}
    raise ValueError(f"unsupported platform {platform!r}; use darwin, linux or win32")


def render(item: Announcement, settings: NotificationVoice,
           platform: str = "linux") -> dict:
    """Dispatch to the configured backend's payload builder."""
    if settings.backend == "browser":
        return browser_payload(item, settings)
    if settings.backend == "openai_tts":
        return openai_tts_request(item, settings)
    return {"backend": "system", "id": item.id,
            "category": item.category, "priority": int(item.priority),
            **system_command(item, settings, platform)}


def queue_status(queue: SpeakQueue) -> dict:
    """Dashboard/agent-safe summary; no announcement text beyond counts."""
    return {
        "enabled": queue.settings.enabled,
        "backend": queue.settings.backend,
        "ready": len(queue.ready()),
        "deferred": len(queue.deferred()),
        "quiet_hours": list(queue.settings.quiet_hours)
        if queue.settings.quiet_hours else None,
        "in_quiet_hours": queue.settings.in_quiet_hours(queue.clock()),
    }


if __name__ == "__main__":  # pragma: no cover - manual smoke demo, no audio
    demo_settings = NotificationVoice(enabled=True)
    demo_queue = SpeakQueue(demo_settings)
    announce(demo_queue, "approval", {"title": "Archive 12 newsletters", "count": 3})
    announce(demo_queue, "news", {"headlines": ["Markets steady", "Rain expected"]})
    for demo_item in demo_queue.drain():
        print(json.dumps(render(demo_item, demo_settings), indent=2))
