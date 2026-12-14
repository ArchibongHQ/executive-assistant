"""Fixture tests for src/music.py — no network, no real accounts."""
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import music
from music import (AppleMusicAdapter, MusicSchedule, Playlist,
                   PlaylistRegistry, SpotifyAdapter, find_conflicts,
                   preset_schedule, upcoming)

# ------------------------------------------------------------- fixtures

SPOTIFY_PLAYLISTS = {"items": [
    {"id": "pl1", "name": "Morning Mix", "description": "start of day",
     "uri": "spotify:playlist:pl1", "tracks": {"total": 42},
     "owner": {"display_name": "Test User"},
     "images": [{"url": "https://example.invalid/cover.jpg"}]},
    {"id": "pl2", "name": "Deep Focus", "description": "",
     "uri": "spotify:playlist:pl2", "tracks": {"total": 18},
     "owner": {"display_name": "Test User"}, "images": []},
    {"id": None, "name": "broken row"},
]}

SPOTIFY_TRACKS = {"items": [
    {"track": {"id": "t1", "name": "Song One", "duration_ms": 201000,
               "uri": "spotify:track:t1",
               "artists": [{"name": "Artist A"}, {"name": "Artist B"}],
               "album": {"name": "Album One"}}},
    {"track": None},
    {"track": {"id": None, "name": "local file"}},
]}

SPOTIFY_DEVICES = {"devices": [
    {"id": "dev1", "name": "Living Room Speaker", "type": "Speaker",
     "is_active": True, "volume_percent": 40, "supports_volume": True},
    {"id": "dev2", "name": "Phone", "type": "Smartphone",
     "is_active": False, "volume_percent": None, "supports_volume": False},
]}

APPLE_PLAYLISTS = {"data": [
    {"id": "p.abc123", "type": "library-playlists",
     "attributes": {"name": "Evening Calm",
                    "description": {"standard": "wind down"},
                    "artwork": {"url": "https://example.invalid/{w}x{h}.jpg"}},
     "relationships": {"tracks": {"data": [{"id": "s1"}, {"id": "s2"}]}}},
    {"id": "p.def456", "type": "library-playlists",
     "attributes": {"name": "Workout", "description": None}},
]}

APPLE_TRACKS = {"data": [
    {"id": "s1", "type": "library-songs",
     "attributes": {"name": "Track One", "artistName": "Artist C",
                    "albumName": "Album Two", "durationInMillis": 180000}},
]}


# ---------------------------------------------------------------- tests

def test_spotify_parse_playlists():
    pls = SpotifyAdapter.parse_playlists(SPOTIFY_PLAYLISTS)
    assert len(pls) == 2
    assert pls[0].key == "spotify:pl1" and pls[0].track_count == 42
    assert pls[0].image_url.endswith("cover.jpg")
    assert pls[1].image_url == ""


def test_spotify_parse_tracks_skips_nulls():
    tracks = SpotifyAdapter.parse_tracks(SPOTIFY_TRACKS)
    assert len(tracks) == 1
    assert tracks[0].artist == "Artist A, Artist B"
    assert tracks[0].label() == "Artist A, Artist B — Song One"


def test_spotify_parse_devices_and_play_request():
    devs = SpotifyAdapter.parse_devices(SPOTIFY_DEVICES)
    assert devs[0].is_active and devs[0].kind == "speaker"
    assert devs[1].supports_volume is False
    pl = SpotifyAdapter.parse_playlists(SPOTIFY_PLAYLISTS)[0]
    assert SpotifyAdapter.play_request(pl) == {"context_uri": "spotify:playlist:pl1"}
    assert SpotifyAdapter.play_request(pl, "dev1")["device_id"] == "dev1"


def test_spotify_not_connected_without_env():
    os.environ.pop("TEST_SPOTIFY_TOKEN_XYZ", None)
    a = SpotifyAdapter(token_env="TEST_SPOTIFY_TOKEN_XYZ")
    assert a.connected is False
    try:
        a._token()
        raise AssertionError("expected RuntimeError")
    except RuntimeError as e:
        assert "TEST_SPOTIFY_TOKEN_XYZ" in str(e)
    url = a.authorize_url("cid", "http://localhost/callback")
    assert "user-modify-playback-state" in url and "response_type=code" in url


def test_apple_parse_library():
    pls = AppleMusicAdapter.parse_library_playlists(APPLE_PLAYLISTS)
    assert len(pls) == 2
    assert pls[0].key == "apple_music:p.abc123"
    assert pls[0].track_count == 2
    assert "300x300" in pls[0].image_url
    assert pls[1].description == "" and pls[1].track_count is None
    tracks = AppleMusicAdapter.parse_tracks(APPLE_TRACKS)
    assert tracks[0].duration_ms == 180000 and tracks[0].provider == "apple_music"


def test_apple_connected_needs_both_tokens():
    for k in ("TEST_APPLE_DEV_XYZ", "TEST_APPLE_USER_XYZ"):
        os.environ.pop(k, None)
    a = AppleMusicAdapter(dev_token_env="TEST_APPLE_DEV_XYZ",
                          user_token_env="TEST_APPLE_USER_XYZ")
    assert a.connected is False and a.catalog_only is False
    os.environ["TEST_APPLE_DEV_XYZ"] = "dev-token-fixture"
    assert a.connected is False and a.catalog_only is True
    os.environ["TEST_APPLE_USER_XYZ"] = "user-token-fixture"
    assert a.connected is True
    assert a._headers()["Music-User-Token"] == "user-token-fixture"
    for k in ("TEST_APPLE_DEV_XYZ", "TEST_APPLE_USER_XYZ"):
        os.environ.pop(k, None)


def test_registry_unifies_and_searches():
    reg = PlaylistRegistry()
    reg.add(SpotifyAdapter.parse_playlists(SPOTIFY_PLAYLISTS))
    reg.add(AppleMusicAdapter.parse_library_playlists(APPLE_PLAYLISTS))
    assert reg.get("spotify:pl2").name == "Deep Focus"
    assert len(reg.all("apple_music")) == 2
    assert [p.name for p in reg.search("focus")] == ["Deep Focus"]
    st = reg.status(SpotifyAdapter(token_env="TEST_SPOTIFY_TOKEN_XYZ"),
                    AppleMusicAdapter(dev_token_env="TEST_APPLE_DEV_XYZ",
                                      user_token_env="TEST_APPLE_USER_XYZ"))
    assert st["total"] == 4 and st["spotify"]["connected"] is False
    assert st["apple_music"]["connected"] is False


def test_schedule_validation():
    for bad in ({"time_hhmm": "25:00"}, {"time_hhmm": "7am"},
                {"days": ("funday",)}, {"days": ()},
                {"volume_end": 101}, {"ramp_minutes": -1}):
        kw = {"id": "x", "name": "X", "playlist_key": "spotify:pl1",
              "time_hhmm": "07:00"}
        kw.update(bad)
        try:
            MusicSchedule(**kw)
            raise AssertionError(f"expected ValueError for {bad}")
        except ValueError:
            pass


def test_next_run_weekday_logic():
    # 2026-12-14 is a Monday.
    s = MusicSchedule(id="w", name="Wake", playlist_key="spotify:pl1",
                      time_hhmm="07:00", days=("mon", "tue", "wed", "thu", "fri"))
    assert s.next_run(datetime(2026, 12, 14, 6, 0)) == datetime(2026, 12, 14, 7, 0)
    assert s.next_run(datetime(2026, 12, 14, 7, 0)) == datetime(2026, 12, 15, 7, 0)
    # Friday after start -> Monday.
    assert s.next_run(datetime(2026, 12, 18, 8, 0)) == datetime(2026, 12, 21, 7, 0)
    s.enabled = False
    assert s.next_run(datetime(2026, 12, 14, 6, 0)) is None


def test_volume_ramp():
    s = MusicSchedule(id="w", name="Wake", playlist_key="spotify:pl1",
                      time_hhmm="07:00", volume_start=10, volume_end=60,
                      ramp_minutes=10)
    assert s.volume_at(0) == 10
    assert s.volume_at(5) == 35
    assert s.volume_at(10) == 60
    assert s.volume_at(99) == 60
    down = preset_schedule("wind_down", "apple_music:p.abc123", "21:30")
    assert down.volume_at(0) > down.volume_at(30)


def test_presets():
    wake = preset_schedule("wake", "spotify:pl1", "06:30")
    assert wake.days == ("mon", "tue", "wed", "thu", "fri")
    assert wake.volume_start < wake.volume_end and wake.ramp_minutes == 15
    focus = preset_schedule("focus", "spotify:pl2", "09:00")
    assert focus.shuffle is True and focus.duration_minutes == 120
    try:
        preset_schedule("party", "spotify:pl1", "20:00")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


def test_conflicts_same_device_only():
    now = datetime(2026, 12, 14, 5, 0)  # Monday
    a = MusicSchedule(id="a", name="A", playlist_key="spotify:pl1",
                      time_hhmm="07:00", duration_minutes=60, device_id="dev1")
    b = MusicSchedule(id="b", name="B", playlist_key="spotify:pl2",
                      time_hhmm="07:30", duration_minutes=60, device_id="dev1")
    c = MusicSchedule(id="c", name="C", playlist_key="spotify:pl2",
                      time_hhmm="07:30", duration_minutes=60, device_id="dev2")
    d = MusicSchedule(id="d", name="D", playlist_key="spotify:pl2",
                      time_hhmm="09:00", duration_minutes=30, device_id="dev1")
    conflicts = find_conflicts([a, b, c, d], horizon_days=1, now=now)
    pairs = {(x["a"], x["b"]) for x in conflicts}
    assert ("a", "b") in pairs
    assert ("a", "c") not in pairs and ("b", "c") not in pairs
    assert all("d" not in p for p in pairs)
    # Disabled schedules never conflict.
    b.enabled = False
    assert find_conflicts([a, b], horizon_days=1, now=now) == []


def test_upcoming_and_roundtrip():
    now = datetime(2026, 12, 14, 5, 0)
    s1 = preset_schedule("wake", "spotify:pl1", "06:30", schedule_id="s1")
    s2 = preset_schedule("focus", "spotify:pl2", "09:00", schedule_id="s2")
    up = upcoming([s2, s1], now)
    assert [u["schedule_id"] for u in up] == ["s1", "s2"]
    assert MusicSchedule.from_dict(s1.to_dict()) == s1


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
        print("PASS", fn.__name__)
    print(f"{len(fns)}/{len(fns)} tests passed")
