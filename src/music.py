"""Music connect + scheduling for an executive assistant.

Stdlib only. Two streaming adapters behind one registry:

- Spotify: Web API. OAuth access token is read from the environment
  variable named in config (never stored in config or code).
- Apple Music: MusicKit / Apple Music API. Developer token and user
  token are read from environment variables named in config.

Plus a deterministic scheduler: playlist + time + days + volume ramp,
with next-run computation and conflict detection, and generic
automation presets (wake, focus, wind-down).

No network calls happen in parsing/registry/scheduling code. The thin
fetch wrappers are the only network surface and are never exercised by
tests. Nothing here contains personal data; playlists arrive from the
user's own connected accounts at runtime.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass, field, asdict
from datetime import datetime, time, timedelta

PROVIDERS = ("spotify", "apple_music", "local")
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


# ---------------------------------------------------------------- models

@dataclass
class Track:
    id: str
    title: str
    artist: str = ""
    album: str = ""
    duration_ms: int | None = None
    uri: str = ""          # provider URI / catalog id, opaque to us
    provider: str = "local"

    def label(self) -> str:
        return f"{self.artist} — {self.title}" if self.artist else self.title


@dataclass
class Playlist:
    id: str
    name: str
    provider: str = "local"
    description: str = ""
    track_count: int | None = None
    tracks: list[Track] = field(default_factory=list)
    uri: str = ""
    owner: str = ""
    image_url: str = ""

    def __post_init__(self):
        if self.provider not in PROVIDERS:
            raise ValueError(f"unknown provider {self.provider!r}; expected one of {PROVIDERS}")
        if self.track_count is None and self.tracks:
            self.track_count = len(self.tracks)

    @property
    def key(self) -> str:
        """Stable cross-provider identity, e.g. 'spotify:37i9dQZF1DX...'."""
        return f"{self.provider}:{self.id}"


@dataclass
class PlaybackDevice:
    id: str
    name: str
    provider: str = "local"
    kind: str = ""            # speaker / computer / smartphone / tv / ...
    is_active: bool = False
    volume_percent: int | None = None
    supports_volume: bool = True


# ------------------------------------------------------- Spotify adapter

class SpotifyAdapter:
    """Spotify Web API adapter (interface + parsers).

    Auth: OAuth 2.0. The access token lives only in the environment
    variable named by ``token_env`` (default SPOTIFY_ACCESS_TOKEN).
    Refresh-token handling belongs to the host app's secure store; this
    module never sees client secrets.
    """

    API_BASE = "https://api.spotify.com/v1"
    AUTH_URL = "https://accounts.spotify.com/authorize"
    TOKEN_URL = "https://accounts.spotify.com/api/token"
    # Scopes needed for playlist read + playback control.
    SCOPES = (
        "playlist-read-private",
        "playlist-read-collaborative",
        "user-read-playback-state",
        "user-modify-playback-state",
        "user-read-currently-playing",
    )

    # Endpoint templates (documented Web API surface we use).
    ENDPOINTS = {
        "playlists": "/me/playlists",
        "playlist_tracks": "/playlists/{playlist_id}/tracks",
        "devices": "/me/player/devices",
        "play": "/me/player/play",
        "pause": "/me/player/pause",
        "volume": "/me/player/volume",
        "queue": "/me/player/queue",
        "currently_playing": "/me/player/currently-playing",
    }

    def __init__(self, token_env: str = "SPOTIFY_ACCESS_TOKEN"):
        self.token_env = token_env

    @property
    def connected(self) -> bool:
        return bool(os.environ.get(self.token_env))

    def _token(self) -> str:
        tok = os.environ.get(self.token_env, "")
        if not tok:
            raise RuntimeError(
                f"Spotify not connected: set {self.token_env} "
                "(OAuth access token) in the environment / secure store.")
        return tok

    def authorize_url(self, client_id: str, redirect_uri: str, state: str = "") -> str:
        from urllib.parse import urlencode
        q = urlencode({
            "client_id": client_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "scope": " ".join(self.SCOPES),
            **({"state": state} if state else {}),
        })
        return f"{self.AUTH_URL}?{q}"

    # -- parsers (pure, fixture-tested) --
    @staticmethod
    def parse_playlists(payload: dict) -> list[Playlist]:
        out = []
        for item in payload.get("items", []) or []:
            if not item or not item.get("id"):
                continue
            images = item.get("images") or []
            out.append(Playlist(
                id=item["id"],
                name=item.get("name", "Untitled"),
                provider="spotify",
                description=item.get("description", "") or "",
                track_count=(item.get("tracks") or {}).get("total"),
                uri=item.get("uri", ""),
                owner=(item.get("owner") or {}).get("display_name", "") or "",
                image_url=images[0].get("url", "") if images else "",
            ))
        return out

    @staticmethod
    def parse_tracks(payload: dict) -> list[Track]:
        out = []
        for item in payload.get("items", []) or []:
            t = (item or {}).get("track") or item or {}
            if not t.get("id"):
                continue  # local files / removed tracks have null id
            artists = ", ".join(a.get("name", "") for a in t.get("artists", []) if a.get("name"))
            out.append(Track(
                id=t["id"],
                title=t.get("name", "Untitled"),
                artist=artists,
                album=(t.get("album") or {}).get("name", ""),
                duration_ms=t.get("duration_ms"),
                uri=t.get("uri", ""),
                provider="spotify",
            ))
        return out

    @staticmethod
    def parse_devices(payload: dict) -> list[PlaybackDevice]:
        return [PlaybackDevice(
            id=d["id"], name=d.get("name", "Device"), provider="spotify",
            kind=(d.get("type") or "").lower(),
            is_active=bool(d.get("is_active")),
            volume_percent=d.get("volume_percent"),
            supports_volume=bool(d.get("supports_volume", True)),
        ) for d in payload.get("devices", []) or [] if d.get("id")]

    @staticmethod
    def play_request(playlist: Playlist, device_id: str = "") -> dict:
        """Body for PUT /me/player/play (context playback)."""
        body = {"context_uri": playlist.uri or f"spotify:playlist:{playlist.id}"}
        if device_id:
            body["device_id"] = device_id
        return body

    # -- thin live fetch (network; not used by tests) --
    def _get(self, path: str, timeout: int = 15) -> dict:
        req = urllib.request.Request(
            self.API_BASE + path,
            headers={"Authorization": f"Bearer {self._token()}"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def fetch_playlists(self) -> list[Playlist]:
        return self.parse_playlists(self._get(self.ENDPOINTS["playlists"] + "?limit=50"))

    def fetch_devices(self) -> list[PlaybackDevice]:
        return self.parse_devices(self._get(self.ENDPOINTS["devices"]))


# --------------------------------------------------- Apple Music adapter

class AppleMusicAdapter:
    """Apple Music API / MusicKit adapter (interface + parsers).

    Auth needs TWO tokens, both read from named environment variables:
    - developer token: a JWT signed with a MusicKit key from a paid
      Apple Developer account (``dev_token_env``).
    - user token: obtained via MusicKit JS / native authorisation for
      the subscriber's library (``user_token_env``).
    Without both, library access is impossible; catalog search needs
    only the developer token. This module never mints tokens.
    """

    API_BASE = "https://api.music.apple.com/v1"
    ENDPOINTS = {
        "library_playlists": "/me/library/playlists",
        "library_playlist_tracks": "/me/library/playlists/{playlist_id}/tracks",
        "catalog_search": "/catalog/{storefront}/search",
    }

    def __init__(self, dev_token_env: str = "APPLE_MUSIC_DEVELOPER_TOKEN",
                 user_token_env: str = "APPLE_MUSIC_USER_TOKEN",
                 storefront: str = "us"):
        self.dev_token_env = dev_token_env
        self.user_token_env = user_token_env
        self.storefront = storefront

    @property
    def connected(self) -> bool:
        return bool(os.environ.get(self.dev_token_env)
                    and os.environ.get(self.user_token_env))

    @property
    def catalog_only(self) -> bool:
        return bool(os.environ.get(self.dev_token_env)) and not self.connected

    def _headers(self) -> dict:
        dev = os.environ.get(self.dev_token_env, "")
        user = os.environ.get(self.user_token_env, "")
        if not dev:
            raise RuntimeError(
                f"Apple Music not connected: set {self.dev_token_env} "
                "(MusicKit developer token, paid Apple Developer account).")
        h = {"Authorization": f"Bearer {dev}"}
        if user:
            h["Music-User-Token"] = user
        return h

    # -- parsers (pure, fixture-tested) --
    @staticmethod
    def parse_library_playlists(payload: dict) -> list[Playlist]:
        out = []
        for item in payload.get("data", []) or []:
            if not item or not item.get("id"):
                continue
            a = item.get("attributes") or {}
            tracks_rel = ((item.get("relationships") or {}).get("tracks") or {})
            track_count = len(tracks_rel["data"]) if tracks_rel.get("data") is not None else None
            out.append(Playlist(
                id=item["id"],
                name=a.get("name", "Untitled"),
                provider="apple_music",
                description=(a.get("description") or {}).get("standard", "")
                if isinstance(a.get("description"), dict) else (a.get("description") or ""),
                track_count=track_count,
                uri=f"apple-music:library-playlist:{item['id']}",
                image_url=((a.get("artwork") or {}).get("url", "") or "")
                .replace("{w}", "300").replace("{h}", "300"),
            ))
        return out

    @staticmethod
    def parse_tracks(payload: dict) -> list[Track]:
        out = []
        for item in payload.get("data", []) or []:
            if not item or not item.get("id"):
                continue
            a = item.get("attributes") or {}
            out.append(Track(
                id=item["id"],
                title=a.get("name", "Untitled"),
                artist=a.get("artistName", ""),
                album=a.get("albumName", ""),
                duration_ms=a.get("durationInMillis"),
                uri=f"apple-music:song:{item['id']}",
                provider="apple_music",
            ))
        return out

    # -- thin live fetch (network; not used by tests) --
    def _get(self, path: str, timeout: int = 15) -> dict:
        req = urllib.request.Request(self.API_BASE + path, headers=self._headers())
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def fetch_library_playlists(self) -> list[Playlist]:
        return self.parse_library_playlists(
            self._get(self.ENDPOINTS["library_playlists"] + "?limit=100"))


# --------------------------------------------------------- unified registry

class PlaylistRegistry:
    """One view over every connected provider's playlists."""

    def __init__(self):
        self._by_key: dict[str, Playlist] = {}

    def add(self, playlists: list[Playlist]) -> int:
        for p in playlists:
            self._by_key[p.key] = p
        return len(playlists)

    def get(self, key: str) -> Playlist | None:
        return self._by_key.get(key)

    def all(self, provider: str = "") -> list[Playlist]:
        items = [p for p in self._by_key.values()
                 if not provider or p.provider == provider]
        return sorted(items, key=lambda p: (p.provider, p.name.lower()))

    def search(self, query: str) -> list[Playlist]:
        q = query.strip().lower()
        if not q:
            return self.all()
        return [p for p in self.all()
                if q in p.name.lower() or q in p.description.lower()]

    def status(self, spotify: SpotifyAdapter | None = None,
               apple: AppleMusicAdapter | None = None) -> dict:
        """Honest connection state; never claims connected without tokens."""
        return {
            "spotify": {
                "connected": bool(spotify and spotify.connected),
                "playlists": len(self.all("spotify")),
            },
            "apple_music": {
                "connected": bool(apple and apple.connected),
                "catalog_only": bool(apple and apple.catalog_only),
                "playlists": len(self.all("apple_music")),
            },
            "local": {"playlists": len(self.all("local"))},
            "total": len(self._by_key),
        }


# --------------------------------------------------------------- scheduling

@dataclass
class MusicSchedule:
    """Play a playlist at a time, on days, on a device, with a ramp."""
    id: str
    name: str
    playlist_key: str                 # registry key, e.g. "spotify:<id>"
    time_hhmm: str                    # "07:00" local time
    days: tuple[str, ...] = DAYS      # subset of mon..sun
    device_id: str = ""               # empty = provider's active device
    volume_start: int = 20            # percent at start
    volume_end: int = 60              # percent after ramp
    ramp_minutes: int = 10            # 0 = jump straight to volume_end
    fade_out_minutes: int = 0         # optional stop fade (0 = keep playing)
    duration_minutes: int | None = None  # stop after N minutes if set
    shuffle: bool = False
    enabled: bool = True
    preset: str = ""                  # wake / focus / wind_down / ""

    def __post_init__(self):
        if not _TIME_RE.match(self.time_hhmm or ""):
            raise ValueError(f"time_hhmm must be HH:MM 24h, got {self.time_hhmm!r}")
        bad = [d for d in self.days if d not in DAYS]
        if bad or not self.days:
            raise ValueError(f"days must be a non-empty subset of {DAYS}, got {self.days!r}")
        for label, v in (("volume_start", self.volume_start),
                         ("volume_end", self.volume_end)):
            if not 0 <= v <= 100:
                raise ValueError(f"{label} must be 0-100, got {v}")
        if self.ramp_minutes < 0 or self.fade_out_minutes < 0:
            raise ValueError("ramp/fade minutes cannot be negative")
        if self.duration_minutes is not None and self.duration_minutes <= 0:
            raise ValueError("duration_minutes must be positive when set")

    @property
    def start_time(self) -> time:
        h, m = self.time_hhmm.split(":")
        return time(int(h), int(m))

    def volume_at(self, minutes_after_start: float) -> int:
        """Linear ramp from volume_start to volume_end over ramp_minutes."""
        if self.ramp_minutes == 0 or minutes_after_start >= self.ramp_minutes:
            return self.volume_end
        if minutes_after_start <= 0:
            return self.volume_start
        frac = minutes_after_start / self.ramp_minutes
        return round(self.volume_start + frac * (self.volume_end - self.volume_start))

    def next_run(self, now: datetime) -> datetime | None:
        """Next start strictly after ``now`` (local naive datetimes)."""
        if not self.enabled:
            return None
        for offset in range(0, 8):
            day = now.date() + timedelta(days=offset)
            if DAYS[day.weekday()] not in self.days:
                continue
            candidate = datetime.combine(day, self.start_time)
            if candidate > now:
                return candidate
        return None  # unreachable with valid days, kept for safety

    def window(self, start: datetime) -> tuple[datetime, datetime | None]:
        end = (start + timedelta(minutes=self.duration_minutes)
               if self.duration_minutes else None)
        return start, end

    def to_dict(self) -> dict:
        d = asdict(self)
        d["days"] = list(self.days)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "MusicSchedule":
        d = dict(d)
        if isinstance(d.get("days"), list):
            d["days"] = tuple(d["days"])
        return cls(**d)


def find_conflicts(schedules: list[MusicSchedule],
                   horizon_days: int = 7,
                   now: datetime | None = None) -> list[dict]:
    """Overlaps between enabled schedules over the next ``horizon_days``.

    Two schedules conflict when their play windows overlap on the same
    device (empty device = default device, conflicts with everything
    on the default). Schedules without a duration are treated as
    open-ended until the next schedule on that device or 4 hours,
    whichever is sooner — a stated assumption, not hidden magic.
    """
    now = now or datetime.now()
    runs: list[tuple[datetime, datetime, MusicSchedule]] = []
    for s in schedules:
        if not s.enabled:
            continue
        cursor = now - timedelta(days=1)
        while True:
            nxt = s.next_run(cursor)
            if nxt is None or nxt > now + timedelta(days=horizon_days):
                break
            end = nxt + timedelta(minutes=s.duration_minutes or 240)
            runs.append((nxt, end, s))
            cursor = nxt
    runs.sort(key=lambda r: r[0])
    conflicts = []
    for i, (a_start, a_end, a) in enumerate(runs):
        for b_start, b_end, b in runs[i + 1:]:
            if b_start >= a_end:
                break
            if a.id == b.id:
                continue
            same_device = (a.device_id == b.device_id) or not a.device_id or not b.device_id
            if same_device:
                conflicts.append({
                    "a": a.id, "b": b.id,
                    "a_name": a.name, "b_name": b.name,
                    "overlap_start": b_start.isoformat(),
                    "device_id": a.device_id or b.device_id or "default",
                })
    # Dedupe identical pairs at the same time.
    seen, unique = set(), []
    for c in conflicts:
        k = (c["a"], c["b"], c["overlap_start"])
        if k not in seen:
            seen.add(k)
            unique.append(c)
    return unique


def upcoming(schedules: list[MusicSchedule], now: datetime,
             limit: int = 10) -> list[dict]:
    """Next runs across all enabled schedules, soonest first."""
    out = []
    for s in schedules:
        nxt = s.next_run(now)
        if nxt:
            out.append({"schedule_id": s.id, "name": s.name,
                        "playlist_key": s.playlist_key,
                        "device_id": s.device_id or "default",
                        "next_run": nxt.isoformat(),
                        "volume_start": s.volume_start,
                        "volume_end": s.volume_end,
                        "ramp_minutes": s.ramp_minutes})
    return sorted(out, key=lambda r: r["next_run"])[:limit]


# ------------------------------------------------------------- presets

def preset_schedule(preset: str, playlist_key: str, time_hhmm: str,
                    schedule_id: str = "", device_id: str = "") -> MusicSchedule:
    """Generic automation presets. Times/playlists are the user's choice;
    presets only set sensible volume/ramp/duration behaviour."""
    base = {"id": schedule_id or f"preset-{preset}", "playlist_key": playlist_key,
            "time_hhmm": time_hhmm, "device_id": device_id, "preset": preset}
    if preset == "wake":
        return MusicSchedule(name="Wake up", days=("mon", "tue", "wed", "thu", "fri"),
                             volume_start=10, volume_end=55, ramp_minutes=15,
                             duration_minutes=60, **base)
    if preset == "focus":
        return MusicSchedule(name="Focus", volume_start=35, volume_end=35,
                             ramp_minutes=2, duration_minutes=120,
                             shuffle=True, **base)
    if preset == "wind_down":
        return MusicSchedule(name="Wind down", volume_start=40, volume_end=15,
                             ramp_minutes=30, fade_out_minutes=10,
                             duration_minutes=90, **base)
    raise ValueError(f"unknown preset {preset!r}; expected wake, focus or wind_down")
