"""Tests for src/player.py. No VLC, no network, no audio device needed."""

import base64
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import player
from player import (
    LibVlcInterface,
    PlaybackSchedule,
    PlayerInstall,
    PlayerQueue,
    PlayerUnavailable,
    ScheduledPlaybackEngine,
    Track,
)


def _tracks(n=3):
    return [Track(uri=f"/music/track{i}.mp3") for i in range(n)]


def _assert_raises(exc, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except exc:
        return
    raise AssertionError(f"expected {exc.__name__} from {fn.__name__}")


# --- detection -------------------------------------------------------------

def test_detect_vlc_well_known_windows():
    env = {"ProgramFiles": r"C:\Program Files",
           "ProgramFiles(x86)": r"C:\Program Files (x86)"}
    expected = os.path.join(r"C:\Program Files", "VideoLAN", "VLC", "vlc.exe")
    got = player.detect_vlc("Windows", env, which=lambda _: None,
                            exists=lambda p: p == expected)
    assert got.available and got.path == expected
    assert got.found_via == "well-known"


def test_detect_vlc_macos_and_linux_path_fallback():
    mac = player.detect_vlc(
        "Darwin", {}, which=lambda _: None,
        exists=lambda p: p == "/Applications/VLC.app/Contents/MacOS/VLC")
    assert mac.available
    linux = player.detect_vlc("Linux", {}, which=lambda n: "/snap/bin/vlc"
                              if n == "vlc" else None,
                              exists=lambda _: False)
    assert linux.available and linux.found_via == "path"


def test_detect_vlc_absent_is_honest():
    got = player.detect_vlc("Linux", {}, which=lambda _: None,
                            exists=lambda _: False)
    assert not got.available and got.path is None


def test_detect_fallbacks_and_status():
    fallbacks = player.detect_fallbacks(
        "Linux", which=lambda n: "/usr/bin/mpv" if n == "mpv" else None,
        exists=lambda _: False)
    assert [f.name for f in fallbacks] == ["mpv", "ffplay"]
    assert fallbacks[0].available and not fallbacks[1].available

    status = player.player_status("Linux", {}, which=lambda _: None,
                                  exists=lambda _: False)
    assert status["state"] == "not_connected"
    assert status["active_player"] is None
    assert "Install VLC" in status["detail"]

    status = player.player_status(
        "Linux", {}, which=lambda n: "/usr/bin/vlc" if n == "vlc" else None,
        exists=lambda _: False)
    assert status["state"] == "available" and status["active_player"] == "vlc"


# --- libvlc ----------------------------------------------------------------

class _FakeLib:
    def libvlc_get_version(self):
        return b"3.0.21 Vetinari"


def test_libvlc_unavailable_state():
    iface = LibVlcInterface(library_path="/nope/libvlc.so",
                            loader=lambda p: (_ for _ in ()).throw(
                                OSError("cannot open shared object")))
    assert iface.load() is False
    assert iface.available is False
    assert "could not load" in iface.error
    _assert_raises(PlayerUnavailable, iface.version)


def test_libvlc_fake_loader():
    iface = LibVlcInterface(library_path="libvlc.so.5",
                            loader=lambda p: _FakeLib())
    assert iface.load() is True and iface.available
    assert iface.version() == "3.0.21 Vetinari"
    assert iface.load() is True  # idempotent


def test_find_libvlc():
    got = player.find_libvlc("Linux", {},
                             exists=lambda p: p == "/usr/lib/libvlc.so.5",
                             find_library=lambda _: None)
    assert got["available"] and got["path"] == "/usr/lib/libvlc.so.5"
    got = player.find_libvlc("Linux", {}, exists=lambda _: False,
                             find_library=lambda _: None)
    assert got == {"path": None, "available": False, "found_via": ""}


# --- volume + command builders ---------------------------------------------

def test_volume_mapping():
    assert player.percent_to_vlc_volume(0) == 0
    assert player.percent_to_vlc_volume(100) == 256
    assert player.percent_to_vlc_volume(50) == 128
    assert player.vlc_volume_to_percent(256) == 100.0
    _assert_raises(ValueError, player.percent_to_vlc_volume, 201)
    _assert_raises(ValueError, player.vlc_volume_to_percent, 513)


def test_rc_commands():
    assert player.build_rc_command("play") == "play"
    assert player.build_rc_command("pause") == "pause"
    assert player.build_rc_command("stop") == "stop"
    assert player.build_rc_command("previous") == "prev"
    assert player.build_rc_command("add", uri="/music/a b.mp3") == \
        "add /music/a b.mp3"
    assert player.build_rc_command("enqueue", uri="https://x/y.mp3") == \
        "enqueue https://x/y.mp3"
    assert player.build_rc_command("volume", percent=50) == "volume 128"
    assert player.build_rc_command("seek", seconds=90) == "seek 90"
    assert player.build_rc_command("seek", seconds=10, relative=True) == "seek +10"
    assert player.build_rc_command("seek", seconds=-10, relative=True) == "seek -10"
    assert player.build_rc_command("goto", index=2) == "goto 2"
    _assert_raises(ValueError, player.build_rc_command, "add", uri="")
    _assert_raises(ValueError, player.build_rc_command, "add", uri="a\nquit")
    _assert_raises(ValueError, player.build_rc_command, "seek", seconds=-5)
    _assert_raises(ValueError, player.build_rc_command, "bogus")


def test_http_requests():
    req = player.build_http_request("pause")
    assert req.url == "http://127.0.0.1:8080/requests/status.xml?command=pl_pause"
    assert req.headers == {}

    req = player.build_http_request("play", uri="/music/a b.mp3",
                                    password="s3cret")
    assert "command=in_play" in req.url and "a+b.mp3" in req.url
    expected = "Basic " + base64.b64encode(b":s3cret").decode()
    assert req.headers["Authorization"] == expected
    assert "s3cret" not in repr(req) and expected not in repr(req)

    req = player.build_http_request("volume", percent=100)
    assert "command=volume" in req.url and "val=256" in req.url
    req = player.build_http_request("seek", seconds=30, relative=True)
    assert "val=%2B30" in req.url
    req = player.build_http_request("status")
    assert req.url.endswith("/requests/status.xml")
    _assert_raises(ValueError, player.build_http_request, "enqueue", uri="")
    _assert_raises(ValueError, player.build_http_request, "bogus")


def test_launch_command():
    vlc = PlayerInstall("vlc", "/usr/bin/vlc", True, "path")
    argv = player.build_launch_command(vlc, ["/music/a.mp3"],
                                       volume_percent=50)
    assert argv[0] == "/usr/bin/vlc"
    assert "--extraintf" in argv and "rc" in argv
    assert "127.0.0.1:4212" in argv and "--volume=128" in argv
    assert argv[-1] == "/music/a.mp3"

    argv = player.build_launch_command(vlc, interface="http",
                                       http_password="pw")
    assert "http" in argv and "127.0.0.1" in argv

    mpv = PlayerInstall("mpv", "/usr/bin/mpv", True, "path")
    assert player.build_launch_command(mpv, volume_percent=40)[1:] == \
        ["--no-video", "--volume=40"]

    missing = PlayerInstall("vlc", None, False)
    _assert_raises(PlayerUnavailable, player.build_launch_command, missing)
    _assert_raises(ValueError, player.build_launch_command, vlc,
                   interface="telnet")


# --- queue -----------------------------------------------------------------

def test_queue_basics():
    queue = PlayerQueue(_tracks(3))
    assert len(queue) == 3 and queue.current.title == "track0"
    assert queue.next().title == "track1"
    assert queue.next().title == "track2"
    assert queue.next() is None  # repeat off, end of queue
    assert queue.previous().title == "track1"
    queue.add(Track(uri="/music/extra.flac"))
    assert len(queue) == 4
    queue.insert(0, Track(uri="/music/first.mp3"))
    assert queue.current.title == "track1"  # index followed the track
    removed = queue.remove(0)
    assert removed.title == "first"
    queue.move(0, 2)
    assert queue.tracks[2].title == "track0"
    assert queue.jump(1).title == "track2"
    _assert_raises(IndexError, queue.jump, 99)
    queue.clear()
    assert len(queue) == 0 and queue.current is None and queue.next() is None


def test_queue_repeat_and_shuffle():
    queue = PlayerQueue(_tracks(2), repeat="one")
    assert queue.next().title == "track0"            # automatic: stays
    assert queue.next(automatic=False).title == "track1"  # manual skip escapes

    queue = PlayerQueue(_tracks(2), repeat="all")
    queue.next()
    assert queue.next().title == "track0"  # wraps

    queue = PlayerQueue(_tracks(5), shuffle=True, shuffle_seed=7)
    seen = {queue.current.title}
    for _ in range(4):
        seen.add(queue.next().title)
    assert len(seen) == 5  # every track once before repeating
    assert queue.next() is None

    again = PlayerQueue(_tracks(5), shuffle=True, shuffle_seed=7)
    order = [again.current.title] + [again.next().title for _ in range(4)]
    assert order == [t for t in order] and len(set(order)) == 5

    _assert_raises(ValueError, PlayerQueue, [], repeat="sometimes")


def test_queue_round_trip():
    queue = PlayerQueue(_tracks(3), repeat="all", shuffle=True)
    queue.next()
    restored = PlayerQueue.from_dict(queue.to_dict())
    assert [t.uri for t in restored.tracks] == [t.uri for t in queue.tracks]
    assert restored.current_index == queue.current_index
    assert restored.repeat == "all" and restored.shuffle is True


# --- media scan + M3U ------------------------------------------------------

def test_scan_media_library():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "a.mp3").write_bytes(b"x")
        (root / "b.FLAC").write_bytes(b"x")
        (root / "notes.txt").write_bytes(b"x")
        (root / "sub").mkdir()
        (root / "sub" / "c.ogg").write_bytes(b"x")
        (root / ".hidden.mp3").write_bytes(b"x")

        found = player.scan_media_library([root, root / "missing"])
        assert [t.title for t in found] == ["a", "b", "c"]
        flat = player.scan_media_library([root], recursive=False)
        assert [t.title for t in flat] == ["a", "b"]
        capped = player.scan_media_library([root], max_files=1)
        assert len(capped) == 1


def test_m3u_round_trip():
    text = ("#EXTM3U\n"
            "#EXTINF:213,Morning Song\n/music/morning.mp3\n"
            "#EXTINF:-1,Stream\nhttps://example.com/radio.mp3\n"
            "relative/track.wav\n")
    tracks = player.parse_m3u(text, base_dir="/music")
    assert [t.title for t in tracks] == ["Morning Song", "Stream", "track"]
    assert tracks[0].duration_s == 213
    assert tracks[1].duration_s is None and tracks[1].is_stream
    assert tracks[2].uri == "/music/relative/track.wav"

    restored = player.parse_m3u(player.write_m3u(tracks))
    assert [t.uri for t in restored] == [t.uri for t in tracks]
    assert restored[0].title == "Morning Song"


# --- scheduling ------------------------------------------------------------

class FakeController:
    def __init__(self):
        self.calls = []

    def play_playlist(self, tracks, volume_percent, schedule):
        self.calls.append(("play", schedule.id, len(tracks), volume_percent))

    def stop(self, schedule):
        self.calls.append(("stop", schedule.id))

    def set_volume(self, percent, schedule):
        self.calls.append(("volume", schedule.id, percent))


def _schedule(**overrides):
    data = dict(id="morning", name="Morning playlist", tracks=_tracks(2),
                start_time="06:30", stop_time="07:30",
                volume_start=20.0, volume_end=60.0, ramp_minutes=10)
    data.update(overrides)
    return PlaybackSchedule(**data)


def test_schedule_validation():
    _assert_raises(ValueError, _schedule, start_time="6:30am")
    _assert_raises(ValueError, _schedule, stop_time="06:30")
    _assert_raises(ValueError, _schedule, tracks=[])
    _assert_raises(ValueError, _schedule, days=frozenset({7}))
    _assert_raises(ValueError, _schedule, volume_end=250)
    schedule = _schedule()
    assert schedule.volume_at(0) == 20.0
    assert schedule.volume_at(5) == 40.0
    assert schedule.volume_at(99) == 60.0
    assert _schedule(ramp_minutes=0).volume_at(0) == 60.0


def test_engine_start_ramp_stop():
    controller = FakeController()
    engine = ScheduledPlaybackEngine([_schedule()], controller)

    assert engine.tick(datetime(2026, 12, 14, 6, 29)) == []
    events = engine.tick(datetime(2026, 12, 14, 6, 30))
    assert [e["kind"] for e in events] == ["start"]
    assert events[0]["volume"] == 20.0 and events[0]["tracks"] == 2
    assert engine.active_ids == ["morning"]
    # Same minute again: no double start.
    assert engine.tick(datetime(2026, 12, 14, 6, 30, 45)) == []

    events = engine.tick(datetime(2026, 12, 14, 6, 35))
    assert [(e["kind"], e["volume"]) for e in events] == [("volume", 40.0)]
    events = engine.tick(datetime(2026, 12, 14, 6, 40))
    assert [(e["kind"], e["volume"]) for e in events] == [("volume", 60.0)]
    assert engine.tick(datetime(2026, 12, 14, 6, 45)) == []  # ramp done

    events = engine.tick(datetime(2026, 12, 14, 7, 30))
    assert [e["kind"] for e in events] == ["stop"]
    assert engine.active_ids == []
    assert controller.calls == [
        ("play", "morning", 2, 20.0),
        ("volume", "morning", 40.0),
        ("volume", "morning", 60.0),
        ("stop", "morning"),
    ]


def test_engine_days_and_disabled():
    # 2026-12-14 is a Monday (weekday 0).
    weekdays = _schedule(days=frozenset({0, 1, 2, 3, 4}))
    engine = ScheduledPlaybackEngine([weekdays])
    assert engine.tick(datetime(2026, 12, 19, 6, 30)) == []  # Saturday
    assert len(engine.tick(datetime(2026, 12, 14, 6, 30))) == 1

    engine = ScheduledPlaybackEngine([_schedule(enabled=False)])
    assert engine.tick(datetime(2026, 12, 14, 6, 30)) == []


def test_engine_overnight_stop():
    schedule = _schedule(start_time="22:00", stop_time="00:30",
                         ramp_minutes=0)
    controller = FakeController()
    engine = ScheduledPlaybackEngine([schedule], controller)
    assert [e["kind"] for e in engine.tick(datetime(2026, 12, 14, 22, 0))] \
        == ["start"]
    assert engine.tick(datetime(2026, 12, 14, 23, 59)) == []
    assert [e["kind"] for e in engine.tick(datetime(2026, 12, 15, 0, 30))] \
        == ["stop"]
    assert controller.calls[-1] == ("stop", "morning")


def test_engine_missed_start_not_replayed():
    engine = ScheduledPlaybackEngine([_schedule()])
    # Process was asleep at 06:30; ticking later must not fire late.
    assert engine.tick(datetime(2026, 12, 14, 6, 31)) == []
    assert engine.active_ids == []


def test_schedule_next_start_and_round_trip():
    schedule = _schedule(days=frozenset({0}))  # Mondays only
    nxt = schedule.next_start(datetime(2026, 12, 14, 6, 0))   # Monday
    assert nxt == datetime(2026, 12, 14, 6, 30)
    nxt = schedule.next_start(datetime(2026, 12, 14, 7, 0))
    assert nxt == datetime(2026, 12, 21, 6, 30)  # next Monday
    assert _schedule(enabled=False).next_start(datetime(2026, 12, 14)) is None

    restored = PlaybackSchedule.from_dict(schedule.to_dict())
    assert restored.start_time == "06:30" and restored.days == frozenset({0})
    assert [t.uri for t in restored.tracks] == [t.uri for t in schedule.tracks]


def test_engine_duplicate_and_remove():
    engine = ScheduledPlaybackEngine([_schedule()])
    _assert_raises(ValueError, engine.add, _schedule())
    assert engine.remove("morning") is True
    assert engine.remove("morning") is False


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except Exception as exc:  # noqa: BLE001
                failures += 1
                print(f"FAIL {name}: {exc!r}")
    raise SystemExit(1 if failures else 0)
