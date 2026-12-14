"""Fixture tests for src/voice.py — no audio, no network, fixed clock."""
import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from voice import (  # noqa: E402
    Announcement, NotificationVoice, Priority, SpeakQueue, announce,
    browser_payload, clean_text, openai_tts_request, queue_status, render,
    system_command,
)

DAY = datetime(2026, 12, 14, 10, 0)     # Monday 10:00 local
NIGHT = datetime(2026, 12, 14, 23, 30)  # inside 22:00-07:00 quiet hours


def make_queue(when=DAY, **overrides):
    settings = NotificationVoice(enabled=True, **overrides)
    return SpeakQueue(settings, clock=lambda: when)


# -- settings -------------------------------------------------------------

def test_defaults_are_opt_in_and_safe():
    s = NotificationVoice()
    assert s.enabled is False
    assert s.backend == "browser"
    assert s.tts_api_key_env == "OPENAI_API_KEY"  # name only, never a key


def test_rate_volume_pitch_clamped():
    s = NotificationVoice(rate=9999, volume=5, pitch=0.1)
    assert (s.rate, s.volume, s.pitch) == (400, 1.0, 0.5)


@pytest.mark.parametrize("kwargs", [
    {"backend": "carrier-pigeon"},
    {"language": "xx"},
    {"categories": ("approval", "gossip")},
    {"quiet_hours": ("22:00", "22:00")},
    {"quiet_hours": ("10pm", "7am")},
    {"voice": "evil; rm -rf /"},
    {"tts_api_key_env": "sk-not-a-name"},
    {"tts_base_url": "http://example.com/v1"},
])
def test_invalid_settings_rejected(kwargs):
    with pytest.raises(ValueError):
        NotificationVoice(**kwargs)


def test_update_validates_and_rolls_back():
    s = NotificationVoice(enabled=True)
    s.update(rate=200, voice="Samantha")
    assert (s.rate, s.voice) == (200, "Samantha")
    with pytest.raises(ValueError):
        s.update(backend="nope")
    assert s.backend == "browser"  # unchanged after failed update
    with pytest.raises(ValueError):
        s.update(unknown_field=1)


def test_settings_round_trip():
    s = NotificationVoice(enabled=True, categories=("approval", "news"),
                          quiet_hours=("22:00", "07:00"), rate=190)
    assert NotificationVoice.from_dict(s.to_dict()) == s


# -- quiet hours ----------------------------------------------------------

def test_quiet_hours_overnight_and_same_day():
    s = NotificationVoice(quiet_hours=("22:00", "07:00"))
    assert s.in_quiet_hours(NIGHT)
    assert s.in_quiet_hours(datetime(2026, 12, 15, 6, 59))
    assert not s.in_quiet_hours(DAY)
    assert not s.in_quiet_hours(datetime(2026, 12, 14, 7, 0))  # end exclusive
    lunch = NotificationVoice(quiet_hours=("13:00", "14:00"))
    assert lunch.in_quiet_hours(datetime(2026, 12, 14, 13, 30))
    assert not lunch.in_quiet_hours(DAY)


def test_quiet_hours_end_rolls_to_next_morning():
    s = NotificationVoice(quiet_hours=("22:00", "07:00"))
    assert s.quiet_hours_end(NIGHT) == datetime(2026, 12, 15, 7, 0)
    assert s.quiet_hours_end(DAY) is None


# -- queue ----------------------------------------------------------------

def test_disabled_or_disallowed_category_is_silent():
    q = SpeakQueue(NotificationVoice(enabled=False), clock=lambda: DAY)
    assert q.enqueue("Hello") is None
    q2 = make_queue(categories=("approval",))
    assert q2.enqueue("Headline", category="news") is None
    assert q2.enqueue("Approve this", category="approval") is not None


def test_priority_order_then_fifo():
    q = make_queue()
    q.enqueue("low one", priority=Priority.LOW)
    q.enqueue("urgent one", priority=Priority.URGENT)
    q.enqueue("normal one")
    q.enqueue("normal two")
    assert [i.text for i in q.drain()] == [
        "urgent one", "normal one", "normal two", "low one"]
    assert len(q) == 0 and q.pop_next() is None


def test_dedupe_collapses_repeats_within_window():
    q = make_queue()
    assert q.enqueue("Same news", category="news") is not None
    assert q.enqueue("same   NEWS", category="news") is None   # normalised
    assert q.enqueue("Same news", category="general") is not None  # other cat
    assert len(q) == 2


def test_quiet_hours_defers_but_urgent_bypasses():
    q = make_queue(when=NIGHT, quiet_hours=("22:00", "07:00"))
    news = q.enqueue("Late headline", category="news", priority=Priority.LOW)
    urgent = q.enqueue("Deadline tonight", category="deadline",
                       priority=Priority.URGENT)
    high = q.enqueue("Approval please", category="approval",
                     priority=Priority.HIGH)
    assert news.not_before > NIGHT.timestamp()
    assert high.not_before > NIGHT.timestamp()   # HIGH does not bypass
    assert urgent.not_before == 0.0              # URGENT deadline does
    assert [i.text for i in q.ready()] == ["Deadline tonight"]
    assert len(q.deferred()) == 2
    status = queue_status(q)
    assert status["in_quiet_hours"] and status["ready"] == 1


def test_announcement_validation_and_cleaning():
    assert clean_text("  a\n\t b\x00c ") == "a b c"
    assert len(clean_text("x" * 900)) == 500
    with pytest.raises(ValueError):
        Announcement(text="   ")
    with pytest.raises(ValueError):
        Announcement(text="hi", category="gossip")


# -- templates ------------------------------------------------------------

def test_templates_render_and_prioritise():
    q = make_queue()
    a = announce(q, "approval", {"title": "Pay invoice", "count": 3})
    assert a.text.startswith("3 items need your approval")
    assert a.priority == Priority.HIGH
    d = announce(q, "deadline", {"title": "Tax filing", "when": "tomorrow",
                                 "urgent": True})
    assert d.priority == Priority.URGENT and "Urgent deadline" in d.text
    n = announce(q, "news", {"headlines": ["One", "Two", "Three", "Four"],
                             "source": "wire"})
    assert "Four" not in n.text and n.priority == Priority.LOW
    m = announce(q, "money", {"summary": "balance low", "alert": True})
    assert m.text.startswith("Money alert")
    h = announce(q, "health", {"summary": "steps goal reached"})
    assert h.priority == Priority.LOW
    with pytest.raises(ValueError):
        announce(q, "approval", {})


# -- backends -------------------------------------------------------------

def test_browser_payload():
    s = NotificationVoice(enabled=True, rate=350, voice="Google UK English")
    item = Announcement(text="Hello there", category="general")
    payload = browser_payload(item, s)
    assert payload["rate"] == 2.0 and payload["voice"] == "Google UK English"
    assert payload["text"] == "Hello there"


def test_openai_tts_request_carries_env_name_not_key():
    s = NotificationVoice(enabled=True, backend="openai_tts",
                          tts_api_key_env="MY_TTS_KEY")
    req = openai_tts_request(Announcement(text="Read this"), s)
    assert req["url"].endswith("/audio/speech")
    assert req["api_key_env"] == "MY_TTS_KEY"
    assert "Authorization" not in str(req)
    assert req["json"]["input"] == "Read this"


NASTY = '"; rm -rf /; $(reboot) `id` | cat /etc/passwd'


@pytest.mark.parametrize("platform,prog", [
    ("darwin", "say"), ("linux", "espeak-ng"), ("win32", "powershell")])
def test_system_command_never_shell_injects(platform, prog):
    s = NotificationVoice(enabled=True, backend="system", voice="Samantha")
    cmd = system_command(Announcement(text=NASTY), s, platform)
    assert cmd["argv"][0] == prog
    # Text is exactly one argv element (mac/linux) or stdin (windows);
    # it is never spliced into a command string.
    if platform == "win32":
        assert cmd["stdin"] == NASTY
        assert all(NASTY not in arg for arg in cmd["argv"])
    else:
        assert cmd["argv"][-1] == NASTY
        assert cmd["argv"].count(NASTY) == 1


def test_render_dispatches_by_backend():
    item = Announcement(text="Ping")
    assert render(item, NotificationVoice(enabled=True))["backend"] == "browser"
    assert render(item, NotificationVoice(
        enabled=True, backend="openai_tts"))["backend"] == "openai_tts"
    sys_render = render(item, NotificationVoice(
        enabled=True, backend="system"), platform="linux")
    assert sys_render["argv"][0] == "espeak-ng"
    with pytest.raises(ValueError):
        system_command(item, NotificationVoice(enabled=True), "plan9")
