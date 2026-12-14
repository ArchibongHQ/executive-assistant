"""Native VLC player integration (stdlib only).

What this module does
---------------------
* Detects a system VLC install per OS (PATH + well-known locations) and
  fallback players (mpv, ffplay). Detection never executes anything.
* Wraps libvlc through ctypes behind an honest availability check: if the
  shared library cannot be loaded, every call raises PlayerUnavailable
  instead of pretending to play.
* Builds VLC RC-interface and HTTP-interface commands (play / pause / stop /
  volume / seek / playlist add ...) as pure data, so they are unit-testable
  without VLC installed. A thin sender is included for real use.
* PlayerQueue: ordered playback queue with repeat / deterministic shuffle.
* ScheduledPlaybackEngine: deterministic tick(now) scheduler — play a
  playlist at a time, stop at a time, ramp volume — driven by an injected
  clock and controller, so tests need no sleeping and no audio device.
* Media library scan (audio extensions) and M3U playlist read/write.

Honest limits
-------------
* Nothing here bundles VLC. A system install is detected, not shipped.
  VLC is GPLv2+ and libvlc is LGPLv2.1+; see docs/PLAYER.md before
  redistributing either.
* DRM-protected streams (for example Spotify or Apple Music catalogue
  playback) cannot be played through VLC. This player handles local files
  and streams the user is entitled to play.
* Scheduling only fires while the host process is running and ticking.
"""

from __future__ import annotations

import base64
import ctypes
import ctypes.util
import os
import platform
import random
import shutil
import socket
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Callable, Iterable, Optional, Protocol, Sequence

__all__ = [
    "AUDIO_EXTENSIONS",
    "HttpRequest",
    "LibVlcInterface",
    "PlaybackSchedule",
    "PlayerInstall",
    "PlayerQueue",
    "PlayerUnavailable",
    "ScheduledPlaybackEngine",
    "Track",
    "build_http_request",
    "build_launch_command",
    "build_rc_command",
    "detect_fallbacks",
    "detect_vlc",
    "find_libvlc",
    "parse_m3u",
    "percent_to_vlc_volume",
    "player_status",
    "scan_media_library",
    "vlc_volume_to_percent",
    "write_m3u",
]


class PlayerUnavailable(RuntimeError):
    """Raised when a player backend is not actually available."""


# --------------------------------------------------------------------------
# Tracks
# --------------------------------------------------------------------------

AUDIO_EXTENSIONS = frozenset(
    {
        ".mp3", ".flac", ".wav", ".wave", ".ogg", ".oga", ".opus",
        ".m4a", ".m4b", ".aac", ".wma", ".aif", ".aiff", ".alac",
        ".ape", ".mpc", ".wv", ".mid", ".midi",
    }
)


@dataclass
class Track:
    """One playable item: a local path or a stream URL."""

    uri: str
    title: str = ""
    duration_s: Optional[float] = None
    source: str = "local"  # local | stream | playlist name, free text

    def __post_init__(self) -> None:
        if not self.uri or not str(self.uri).strip():
            raise ValueError("track uri must not be empty")
        if not self.title:
            self.title = _title_from_uri(self.uri)
        if self.duration_s is not None and self.duration_s < 0:
            raise ValueError("duration_s must not be negative")

    @property
    def is_stream(self) -> bool:
        return self.uri.startswith(("http://", "https://", "rtsp://", "rtmp://"))

    def to_dict(self) -> dict:
        return {
            "uri": self.uri,
            "title": self.title,
            "duration_s": self.duration_s,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Track":
        return cls(
            uri=data["uri"],
            title=data.get("title", ""),
            duration_s=data.get("duration_s"),
            source=data.get("source", "local"),
        )


def _title_from_uri(uri: str) -> str:
    name = urllib.parse.unquote(uri.rstrip("/").rsplit("/", 1)[-1])
    stem, dot, _ext = name.rpartition(".")
    return (stem if dot else name) or uri


# --------------------------------------------------------------------------
# Detection (never executes anything)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class PlayerInstall:
    name: str  # "vlc" | "mpv" | "ffplay"
    path: Optional[str]
    available: bool
    found_via: str = ""  # "path" | "well-known" | ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "path": self.path,
            "available": self.available,
            "found_via": self.found_via,
        }


def _vlc_candidates(system: str, environ: dict) -> list[str]:
    if system == "Windows":
        roots = [
            environ.get("ProgramFiles", r"C:\Program Files"),
            environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        ]
        return [os.path.join(r, "VideoLAN", "VLC", "vlc.exe") for r in roots]
    if system == "Darwin":
        return [
            "/Applications/VLC.app/Contents/MacOS/VLC",
            os.path.expanduser("~/Applications/VLC.app/Contents/MacOS/VLC"),
        ]
    return ["/usr/bin/vlc", "/usr/local/bin/vlc", "/snap/bin/vlc",
            "/var/lib/flatpak/exports/bin/org.videolan.VLC"]


def _detect(
    name: str,
    path_names: Sequence[str],
    candidates: Sequence[str],
    which: Callable[[str], Optional[str]],
    exists: Callable[[str], bool],
) -> PlayerInstall:
    for candidate in candidates:
        if exists(candidate):
            return PlayerInstall(name, candidate, True, "well-known")
    for path_name in path_names:
        found = which(path_name)
        if found:
            return PlayerInstall(name, found, True, "path")
    return PlayerInstall(name, None, False, "")


def detect_vlc(
    system: Optional[str] = None,
    environ: Optional[dict] = None,
    which: Callable[[str], Optional[str]] = shutil.which,
    exists: Callable[[str], bool] = os.path.isfile,
) -> PlayerInstall:
    """Locate a system VLC binary. Pure lookup; nothing is executed."""
    system = system or platform.system()
    environ = os.environ if environ is None else environ
    return _detect("vlc", ["vlc", "cvlc"], _vlc_candidates(system, environ),
                   which, exists)


def detect_fallbacks(
    system: Optional[str] = None,
    which: Callable[[str], Optional[str]] = shutil.which,
    exists: Callable[[str], bool] = os.path.isfile,
) -> list[PlayerInstall]:
    """Locate fallback players (mpv, ffplay) if VLC is absent."""
    system = system or platform.system()
    if system == "Darwin":
        mpv_candidates = ["/opt/homebrew/bin/mpv", "/usr/local/bin/mpv"]
        ffplay_candidates = ["/opt/homebrew/bin/ffplay", "/usr/local/bin/ffplay"]
    elif system == "Windows":
        mpv_candidates, ffplay_candidates = [], []
    else:
        mpv_candidates = ["/usr/bin/mpv", "/usr/local/bin/mpv"]
        ffplay_candidates = ["/usr/bin/ffplay", "/usr/local/bin/ffplay"]
    return [
        _detect("mpv", ["mpv"], mpv_candidates, which, exists),
        _detect("ffplay", ["ffplay"], ffplay_candidates, which, exists),
    ]


def player_status(
    system: Optional[str] = None,
    environ: Optional[dict] = None,
    which: Callable[[str], Optional[str]] = shutil.which,
    exists: Callable[[str], bool] = os.path.isfile,
) -> dict:
    """Dashboard-shaped status. Honest: unavailable stays unavailable."""
    vlc = detect_vlc(system, environ, which, exists)
    fallbacks = detect_fallbacks(system, which, exists)
    active = vlc if vlc.available else next(
        (f for f in fallbacks if f.available), None)
    return {
        "state": "available" if active else "not_connected",
        "active_player": active.name if active else None,
        "vlc": vlc.to_dict(),
        "fallbacks": [f.to_dict() for f in fallbacks],
        "libvlc": find_libvlc(system, environ, exists),
        "detail": (
            f"{active.name} found at {active.path}" if active
            else "No VLC, mpv or ffplay found. Install VLC to enable playback."
        ),
    }


# --------------------------------------------------------------------------
# libvlc via ctypes (load check + honest unavailable state)
# --------------------------------------------------------------------------


def _libvlc_candidates(system: str, environ: dict) -> list[str]:
    if system == "Windows":
        roots = [
            environ.get("ProgramFiles", r"C:\Program Files"),
            environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        ]
        return [os.path.join(r, "VideoLAN", "VLC", "libvlc.dll") for r in roots]
    if system == "Darwin":
        return [
            "/Applications/VLC.app/Contents/MacOS/lib/libvlc.dylib",
            "/opt/homebrew/lib/libvlc.dylib",
            "/usr/local/lib/libvlc.dylib",
        ]
    return [
        "/usr/lib/libvlc.so.5", "/usr/lib/x86_64-linux-gnu/libvlc.so.5",
        "/usr/lib64/libvlc.so.5", "/usr/local/lib/libvlc.so.5",
    ]


def find_libvlc(
    system: Optional[str] = None,
    environ: Optional[dict] = None,
    exists: Callable[[str], bool] = os.path.isfile,
    find_library: Callable[[str], Optional[str]] = ctypes.util.find_library,
) -> dict:
    """Locate the libvlc shared library without loading it."""
    system = system or platform.system()
    environ = os.environ if environ is None else environ
    for candidate in _libvlc_candidates(system, environ):
        if exists(candidate):
            return {"path": candidate, "available": True, "found_via": "well-known"}
    found = find_library("vlc")
    if found:
        return {"path": found, "available": True, "found_via": "system"}
    return {"path": None, "available": False, "found_via": ""}


class LibVlcInterface:
    """Minimal ctypes binding to libvlc.

    The library is loaded lazily and only on request. If it cannot be
    loaded, ``available`` is False, ``error`` says why, and every playback
    call raises PlayerUnavailable. A fake ``loader`` can be injected in
    tests so no real VLC is needed.
    """

    def __init__(
        self,
        library_path: Optional[str] = None,
        loader: Callable[[str], object] = ctypes.CDLL,
    ) -> None:
        self.library_path = library_path
        self._loader = loader
        self._lib: object = None
        self.error: str = ""

    @property
    def available(self) -> bool:
        return self._lib is not None

    def load(self) -> bool:
        """Try to load libvlc. Returns True on success, never raises."""
        if self._lib is not None:
            return True
        target = self.library_path or find_libvlc()["path"]
        if not target:
            self.error = "libvlc shared library not found on this system"
            return False
        try:
            lib = self._loader(target)
        except OSError as exc:
            self.error = f"could not load {target}: {exc}"
            return False
        self._lib = lib
        self.library_path = target
        self.error = ""
        self._declare_signatures(lib)
        return True

    @staticmethod
    def _declare_signatures(lib: object) -> None:
        """Set argtypes/restype where the symbols exist (best effort)."""
        signatures = {
            "libvlc_new": (ctypes.c_void_p, [ctypes.c_int,
                                             ctypes.POINTER(ctypes.c_char_p)]),
            "libvlc_release": (None, [ctypes.c_void_p]),
            "libvlc_media_new_location": (ctypes.c_void_p,
                                          [ctypes.c_void_p, ctypes.c_char_p]),
            "libvlc_media_player_new_from_media": (ctypes.c_void_p,
                                                   [ctypes.c_void_p]),
            "libvlc_media_player_play": (ctypes.c_int, [ctypes.c_void_p]),
            "libvlc_media_player_pause": (None, [ctypes.c_void_p]),
            "libvlc_media_player_stop": (None, [ctypes.c_void_p]),
            "libvlc_audio_set_volume": (ctypes.c_int,
                                        [ctypes.c_void_p, ctypes.c_int]),
        }
        for name, (restype, argtypes) in signatures.items():
            fn = getattr(lib, name, None)
            if fn is None:
                continue
            try:
                fn.restype = restype
                fn.argtypes = argtypes
            except (AttributeError, TypeError):
                pass  # a fake in tests may not accept attribute writes

    def _require(self) -> object:
        if self._lib is None and not self.load():
            raise PlayerUnavailable(self.error or "libvlc is not available")
        return self._lib

    def version(self) -> str:
        """libvlc version string, or raise PlayerUnavailable."""
        lib = self._require()
        fn = getattr(lib, "libvlc_get_version", None)
        if fn is None:
            raise PlayerUnavailable("libvlc_get_version symbol missing")
        try:
            fn.restype = ctypes.c_char_p
        except (AttributeError, TypeError):
            pass
        raw = fn()
        return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)


# --------------------------------------------------------------------------
# Volume mapping (VLC uses 0..512 where 256 == 100%)
# --------------------------------------------------------------------------


def percent_to_vlc_volume(percent: float) -> int:
    if not 0 <= percent <= 200:
        raise ValueError("volume percent must be between 0 and 200")
    return round(percent * 2.56)


def vlc_volume_to_percent(value: int) -> float:
    if not 0 <= value <= 512:
        raise ValueError("VLC volume value must be between 0 and 512")
    return round(value / 2.56, 1)


# --------------------------------------------------------------------------
# RC interface command builders (pure data)
# --------------------------------------------------------------------------

_RC_SIMPLE = {
    "play": "play",
    "pause": "pause",
    "stop": "stop",
    "next": "next",
    "previous": "prev",
    "clear": "clear",
    "fullscreen": "fullscreen",
    "quit": "quit",
}


def build_rc_command(action: str, **params: object) -> str:
    """Build one VLC RC-interface command line (no trailing newline).

    Actions: play, pause, stop, next, previous, clear, fullscreen, quit,
    add (uri), enqueue (uri), volume (percent), seek (seconds, may be
    signed for relative), goto (index), rate (float).
    """
    action = action.strip().lower()
    if action in _RC_SIMPLE:
        return _RC_SIMPLE[action]
    if action in ("add", "enqueue"):
        uri = str(params.get("uri", "")).strip()
        if not uri:
            raise ValueError(f"{action} requires a uri")
        if "\n" in uri or "\r" in uri:
            raise ValueError("uri must not contain newlines")
        return f"{action} {uri}"
    if action == "volume":
        return f"volume {percent_to_vlc_volume(float(params['percent']))}"
    if action == "seek":
        seconds = params["seconds"]
        if params.get("relative"):
            sign = "+" if float(seconds) >= 0 else ""
            return f"seek {sign}{int(float(seconds))}"
        if float(seconds) < 0:
            raise ValueError("absolute seek must not be negative")
        return f"seek {int(float(seconds))}"
    if action == "goto":
        index = int(params["index"])  # type: ignore[arg-type]
        if index < 0:
            raise ValueError("goto index must not be negative")
        return f"goto {index}"
    if action == "rate":
        rate = float(params["rate"])  # type: ignore[arg-type]
        if rate <= 0:
            raise ValueError("rate must be positive")
        return f"rate {rate:g}"
    raise ValueError(f"unknown RC action: {action!r}")


def send_rc_command(command: str, host: str = "127.0.0.1", port: int = 4212,
                    timeout: float = 5.0) -> str:
    """Send one RC command to a running VLC and return its reply text.

    The RC interface has no authentication, so it must only ever bind to
    localhost (see build_launch_command).
    """
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.sendall((command + "\n").encode("utf-8"))
        sock.settimeout(timeout)
        chunks = []
        try:
            while True:
                data = sock.recv(4096)
                if not data:
                    break
                chunks.append(data)
                if len(data) < 4096:
                    break
        except socket.timeout:
            pass
    return b"".join(chunks).decode("utf-8", "replace")


# --------------------------------------------------------------------------
# HTTP interface request builders (pure data)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class HttpRequest:
    method: str
    url: str
    headers: dict = field(default_factory=dict)

    def __repr__(self) -> str:  # never leak the auth header into logs
        safe = {k: ("<redacted>" if k.lower() == "authorization" else v)
                for k, v in self.headers.items()}
        return f"HttpRequest(method={self.method!r}, url={self.url!r}, headers={safe!r})"


_HTTP_COMMANDS = {
    "pause": "pl_pause",
    "stop": "pl_stop",
    "next": "pl_next",
    "previous": "pl_previous",
    "clear": "pl_empty",
    "fullscreen": "fullscreen",
    "toggle_loop": "pl_loop",
    "toggle_random": "pl_random",
}


def build_http_request(
    action: str,
    base_url: str = "http://127.0.0.1:8080",
    password: str = "",
    **params: object,
) -> HttpRequest:
    """Build one VLC HTTP-interface request (status.xml command form).

    The password is used only to form the Authorization header of the
    returned request; it is never stored on the object or logged.
    """
    action = action.strip().lower()
    query: dict[str, str] = {}
    if action in _HTTP_COMMANDS:
        query["command"] = _HTTP_COMMANDS[action]
    elif action in ("play", "add"):
        uri = str(params.get("uri", "")).strip()
        if not uri:
            raise ValueError(f"{action} requires a uri")
        query = {"command": "in_play", "input": uri}
    elif action == "enqueue":
        uri = str(params.get("uri", "")).strip()
        if not uri:
            raise ValueError("enqueue requires a uri")
        query = {"command": "in_enqueue", "input": uri}
    elif action == "resume":
        query = {"command": "pl_pause", "id": str(params.get("id", ""))}
    elif action == "volume":
        query = {"command": "volume",
                 "val": str(percent_to_vlc_volume(float(params["percent"])))}  # type: ignore[arg-type]
    elif action == "seek":
        seconds = int(float(params["seconds"]))  # type: ignore[arg-type]
        val = f"+{seconds}" if params.get("relative") and seconds >= 0 else str(seconds)
        query = {"command": "seek", "val": val}
    elif action == "status":
        query = {}
    else:
        raise ValueError(f"unknown HTTP action: {action!r}")

    url = base_url.rstrip("/") + "/requests/status.xml"
    if query:
        url += "?" + urllib.parse.urlencode(query)
    headers: dict[str, str] = {}
    if password:
        token = base64.b64encode(f":{password}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {token}"
    return HttpRequest(method="GET", url=url, headers=headers)


def send_http_request(request: HttpRequest, timeout: float = 5.0) -> str:
    req = urllib.request.Request(request.url, headers=request.headers,
                                 method=request.method)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


# --------------------------------------------------------------------------
# Launch command builder
# --------------------------------------------------------------------------


def build_launch_command(
    install: PlayerInstall,
    media: Sequence[str] = (),
    *,
    interface: str = "rc",  # "rc" | "http" | "none"
    rc_port: int = 4212,
    http_port: int = 8080,
    http_password: str = "",
    volume_percent: Optional[float] = None,
    play_and_exit: bool = False,
    no_video: bool = True,
) -> list[str]:
    """argv for starting VLC with a control interface on localhost only.

    Note: an HTTP password passed here is visible in the process list.
    Prefer the RC interface bound to 127.0.0.1, or set the HTTP password
    in VLC preferences instead of argv.
    """
    if not install.available or not install.path:
        raise PlayerUnavailable(f"{install.name} is not installed on this system")
    if interface not in ("rc", "http", "none"):
        raise ValueError("interface must be 'rc', 'http' or 'none'")
    argv = [install.path]
    if install.name == "vlc":
        if no_video:
            argv.append("--no-video")
        if interface == "rc":
            argv += ["--extraintf", "rc", "--rc-host", f"127.0.0.1:{rc_port}",
                     "--rc-quiet"]
        elif interface == "http":
            argv += ["--extraintf", "http", "--http-host", "127.0.0.1",
                     "--http-port", str(http_port)]
            if http_password:
                argv += ["--http-password", http_password]
        if volume_percent is not None:
            argv.append(f"--volume={percent_to_vlc_volume(volume_percent)}")
        if play_and_exit:
            argv.append("--play-and-exit")
    elif install.name == "mpv":
        if no_video:
            argv.append("--no-video")
        if volume_percent is not None:
            argv.append(f"--volume={volume_percent:g}")
    elif install.name == "ffplay":
        argv += ["-nodisp", "-autoexit"]
        if volume_percent is not None:
            argv += ["-volume", str(round(volume_percent))]
    argv += list(media)
    return argv


# --------------------------------------------------------------------------
# Playback queue
# --------------------------------------------------------------------------

REPEAT_MODES = ("off", "all", "one")


class PlayerQueue:
    """Ordered playback queue with repeat modes and seeded shuffle."""

    def __init__(self, tracks: Iterable[Track] = (),
                 repeat: str = "off", shuffle: bool = False,
                 shuffle_seed: int = 0) -> None:
        if repeat not in REPEAT_MODES:
            raise ValueError(f"repeat must be one of {REPEAT_MODES}")
        self._tracks: list[Track] = list(tracks)
        self._index: Optional[int] = 0 if self._tracks else None
        self.repeat = repeat
        self.shuffle = shuffle
        self._rng = random.Random(shuffle_seed)
        self._played: set[int] = {0} if self._tracks else set()

    def __len__(self) -> int:
        return len(self._tracks)

    @property
    def tracks(self) -> list[Track]:
        return list(self._tracks)

    @property
    def current_index(self) -> Optional[int]:
        return self._index

    @property
    def current(self) -> Optional[Track]:
        return self._tracks[self._index] if self._index is not None else None

    def add(self, track: Track) -> int:
        self._tracks.append(track)
        if self._index is None:
            self._index = 0
            self._played = {0}
        return len(self._tracks) - 1

    def extend(self, tracks: Iterable[Track]) -> None:
        for track in tracks:
            self.add(track)

    def insert(self, index: int, track: Track) -> None:
        index = max(0, min(index, len(self._tracks)))
        self._tracks.insert(index, track)
        if self._index is None:
            self._index = 0
        elif index <= self._index:
            self._index += 1

    def remove(self, index: int) -> Track:
        track = self._tracks.pop(index)  # IndexError if out of range
        if not self._tracks:
            self._index = None
        elif self._index is not None and index < self._index:
            self._index -= 1
        elif self._index is not None and self._index >= len(self._tracks):
            self._index = len(self._tracks) - 1
        return track

    def move(self, from_index: int, to_index: int) -> None:
        track = self._tracks.pop(from_index)
        to_index = max(0, min(to_index, len(self._tracks)))
        self._tracks.insert(to_index, track)
        if self._index == from_index:
            self._index = to_index

    def clear(self) -> None:
        self._tracks.clear()
        self._index = None
        self._played.clear()

    def jump(self, index: int) -> Track:
        if not 0 <= index < len(self._tracks):
            raise IndexError("queue index out of range")
        self._index = index
        self._played.add(index)
        return self._tracks[index]

    def next(self, *, automatic: bool = True) -> Optional[Track]:
        """Advance. automatic=True is end-of-track; False is a user skip
        (repeat-one does not trap a manual skip)."""
        if not self._tracks or self._index is None:
            return None
        if automatic and self.repeat == "one":
            return self.current
        if self.shuffle:
            remaining = [i for i in range(len(self._tracks))
                         if i not in self._played and i != self._index]
            if not remaining:
                if self.repeat != "all":
                    return None
                self._played.clear()
                remaining = [i for i in range(len(self._tracks))
                             if i != self._index] or [self._index]
            self._index = self._rng.choice(remaining)
        elif self._index + 1 < len(self._tracks):
            self._index += 1
        elif self.repeat == "all":
            self._index = 0
        else:
            return None
        self._played.add(self._index)
        return self.current

    def previous(self) -> Optional[Track]:
        if not self._tracks or self._index is None:
            return None
        if self._index > 0:
            self._index -= 1
        elif self.repeat == "all":
            self._index = len(self._tracks) - 1
        else:
            return None
        return self.current

    def to_dict(self) -> dict:
        return {
            "tracks": [t.to_dict() for t in self._tracks],
            "current_index": self._index,
            "repeat": self.repeat,
            "shuffle": self.shuffle,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PlayerQueue":
        queue = cls([Track.from_dict(t) for t in data.get("tracks", [])],
                    repeat=data.get("repeat", "off"),
                    shuffle=bool(data.get("shuffle", False)))
        index = data.get("current_index")
        if index is not None and 0 <= index < len(queue):
            queue._index = index
        return queue


# --------------------------------------------------------------------------
# Media library scan + M3U
# --------------------------------------------------------------------------


def scan_media_library(
    roots: Iterable[str | Path],
    *,
    recursive: bool = True,
    extensions: Iterable[str] = AUDIO_EXTENSIONS,
    max_files: int = 10000,
    include_hidden: bool = False,
) -> list[Track]:
    """Scan folders for audio files. Missing roots are skipped, not fatal."""
    exts = {e.lower() if e.startswith(".") else f".{e.lower()}"
            for e in extensions}
    found: list[Track] = []
    for root in roots:
        base = Path(root).expanduser()
        if not base.exists():
            continue
        candidates = base.rglob("*") if recursive else base.glob("*")
        for path in sorted(candidates):
            if len(found) >= max_files:
                return found
            if not path.is_file() or path.suffix.lower() not in exts:
                continue
            if not include_hidden and any(
                    part.startswith(".") for part in path.relative_to(base).parts):
                continue
            found.append(Track(uri=str(path), title=path.stem,
                               source="local"))
    return found


def parse_m3u(text: str, base_dir: str = "") -> list[Track]:
    """Parse M3U / extended M3U text into tracks."""
    tracks: list[Track] = []
    pending_title, pending_duration = "", None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#EXTINF:"):
            meta = line[len("#EXTINF:"):]
            duration, _, title = meta.partition(",")
            try:
                seconds = float(duration)
                pending_duration = seconds if seconds >= 0 else None
            except ValueError:
                pending_duration = None
            pending_title = title.strip()
            continue
        if line.startswith("#"):
            continue
        uri = line
        if base_dir and not uri.startswith(("http://", "https://", "/", "~")) \
                and "://" not in uri:
            uri = os.path.join(base_dir, uri)
        tracks.append(Track(uri=uri, title=pending_title,
                            duration_s=pending_duration, source="playlist"))
        pending_title, pending_duration = "", None
    return tracks


def write_m3u(tracks: Iterable[Track]) -> str:
    lines = ["#EXTM3U"]
    for track in tracks:
        duration = int(track.duration_s) if track.duration_s is not None else -1
        lines.append(f"#EXTINF:{duration},{track.title}")
        lines.append(track.uri)
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# Scheduled playback
# --------------------------------------------------------------------------


def _parse_hhmm(value: str) -> time:
    try:
        parsed = datetime.strptime(value.strip(), "%H:%M").time()
    except (ValueError, AttributeError):
        raise ValueError(f"time must be HH:MM (24h), got {value!r}") from None
    return parsed


@dataclass
class PlaybackSchedule:
    """Play a playlist at a time, optionally stop and ramp volume.

    days: weekday numbers, Monday=0 .. Sunday=6. Empty means every day.
    stop_time earlier than start_time means the stop falls after midnight.
    Volume ramps linearly from volume_start to volume_end over
    ramp_minutes starting at start_time (0 = jump straight to volume_end).
    """

    id: str
    name: str
    tracks: list[Track]
    start_time: str  # "HH:MM"
    stop_time: Optional[str] = None
    days: frozenset[int] = frozenset()
    volume_start: float = 30.0
    volume_end: float = 60.0
    ramp_minutes: int = 0
    enabled: bool = True

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.name.strip():
            raise ValueError("schedule id and name are required")
        if not self.tracks:
            raise ValueError("schedule needs at least one track")
        _parse_hhmm(self.start_time)
        if self.stop_time is not None:
            _parse_hhmm(self.stop_time)
            if self.stop_time == self.start_time:
                raise ValueError("stop_time must differ from start_time")
        if any(d < 0 or d > 6 for d in self.days):
            raise ValueError("days must be weekday numbers 0 (Mon) to 6 (Sun)")
        for label, value in (("volume_start", self.volume_start),
                             ("volume_end", self.volume_end)):
            if not 0 <= value <= 200:
                raise ValueError(f"{label} must be between 0 and 200")
        if self.ramp_minutes < 0:
            raise ValueError("ramp_minutes must not be negative")
        self.days = frozenset(self.days)

    @property
    def start(self) -> time:
        return _parse_hhmm(self.start_time)

    @property
    def stop(self) -> Optional[time]:
        return _parse_hhmm(self.stop_time) if self.stop_time else None

    def runs_on(self, day: date) -> bool:
        return not self.days or day.weekday() in self.days

    def volume_at(self, minutes_since_start: float) -> float:
        """Ramp volume at an offset from start (clamped to the ramp)."""
        if self.ramp_minutes <= 0:
            return self.volume_end
        fraction = max(0.0, min(1.0, minutes_since_start / self.ramp_minutes))
        return round(self.volume_start
                     + (self.volume_end - self.volume_start) * fraction, 1)

    def next_start(self, after: datetime) -> Optional[datetime]:
        """Next start datetime strictly after ``after`` (None if disabled)."""
        if not self.enabled:
            return None
        for offset in range(0, 8):
            day = after.date() + timedelta(days=offset)
            candidate = datetime.combine(day, self.start)
            if candidate > after and self.runs_on(day):
                return candidate
        return None

    def to_dict(self) -> dict:
        return {
            "id": self.id, "name": self.name,
            "tracks": [t.to_dict() for t in self.tracks],
            "start_time": self.start_time, "stop_time": self.stop_time,
            "days": sorted(self.days),
            "volume_start": self.volume_start, "volume_end": self.volume_end,
            "ramp_minutes": self.ramp_minutes, "enabled": self.enabled,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PlaybackSchedule":
        return cls(
            id=data["id"], name=data["name"],
            tracks=[Track.from_dict(t) for t in data["tracks"]],
            start_time=data["start_time"], stop_time=data.get("stop_time"),
            days=frozenset(data.get("days", [])),
            volume_start=data.get("volume_start", 30.0),
            volume_end=data.get("volume_end", 60.0),
            ramp_minutes=data.get("ramp_minutes", 0),
            enabled=bool(data.get("enabled", True)),
        )


class PlaybackController(Protocol):
    """What the scheduler drives. A real adapter sends RC/HTTP commands;
    tests use a fake that records calls."""

    def play_playlist(self, tracks: list[Track], volume_percent: float,
                      schedule: PlaybackSchedule) -> None: ...

    def stop(self, schedule: PlaybackSchedule) -> None: ...

    def set_volume(self, percent: float,
                   schedule: PlaybackSchedule) -> None: ...


class ScheduledPlaybackEngine:
    """Deterministic scheduler. Call tick(now) about once a minute.

    Each start/stop fires once per scheduled date even if tick is called
    repeatedly inside that minute. Volume-ramp steps fire when the rounded
    volume changes. Every action is returned as an event dict and, when a
    controller is supplied, also performed through it. If the process was
    asleep through a start minute, the start is not replayed late — the
    event log stays honest about what actually played.
    """

    def __init__(self, schedules: Iterable[PlaybackSchedule] = (),
                 controller: Optional[PlaybackController] = None) -> None:
        self._schedules: dict[str, PlaybackSchedule] = {}
        for schedule in schedules:
            self.add(schedule)
        self.controller = controller
        self._fired: set[tuple[str, str, date]] = set()  # (id, kind, date)
        self._active: dict[str, date] = {}  # schedule id -> start date
        self._last_volume: dict[str, float] = {}

    @property
    def schedules(self) -> list[PlaybackSchedule]:
        return list(self._schedules.values())

    def add(self, schedule: PlaybackSchedule) -> None:
        if schedule.id in self._schedules:
            raise ValueError(f"duplicate schedule id: {schedule.id!r}")
        self._schedules[schedule.id] = schedule

    def remove(self, schedule_id: str) -> bool:
        self._active.pop(schedule_id, None)
        self._last_volume.pop(schedule_id, None)
        return self._schedules.pop(schedule_id, None) is not None

    @property
    def active_ids(self) -> list[str]:
        return sorted(self._active)

    def tick(self, now: datetime) -> list[dict]:
        events: list[dict] = []
        for schedule in self.schedules:
            if not schedule.enabled:
                continue
            events += self._tick_schedule(schedule, now)
        self._prune(now.date())
        return events

    # -- internals ---------------------------------------------------------

    def _prune(self, today: date) -> None:
        cutoff = today - timedelta(days=2)
        self._fired = {key for key in self._fired if key[2] >= cutoff}

    def _tick_schedule(self, s: PlaybackSchedule, now: datetime) -> list[dict]:
        events: list[dict] = []
        today = now.date()

        # Stop first, so a stop and a start in the same minute order sanely.
        stop_event = self._maybe_stop(s, now)
        if stop_event:
            events.append(stop_event)

        # Start: exact minute match, once per date, only on scheduled days.
        start_key = (s.id, "start", today)
        if (now.time().replace(second=0, microsecond=0) == s.start
                and s.runs_on(today) and start_key not in self._fired):
            self._fired.add(start_key)
            volume = s.volume_at(0)
            self._active[s.id] = today
            self._last_volume[s.id] = volume
            if self.controller:
                self.controller.play_playlist(list(s.tracks), volume, s)
            events.append(self._event("start", s, now, volume=volume,
                                      tracks=len(s.tracks)))
            return events

        # Volume ramp while active.
        if s.id in self._active and s.ramp_minutes > 0:
            started = datetime.combine(self._active[s.id], s.start)
            elapsed_min = (now - started).total_seconds() / 60.0
            # Ramp steps land on whole minutes only, so extra ticks inside
            # a minute never emit partial steps.
            if 0 <= elapsed_min <= s.ramp_minutes \
                    and elapsed_min == int(elapsed_min):
                volume = s.volume_at(elapsed_min)
                if volume != self._last_volume.get(s.id):
                    self._last_volume[s.id] = volume
                    if self.controller:
                        self.controller.set_volume(volume, s)
                    events.append(self._event("volume", s, now, volume=volume))
        return events

    def _maybe_stop(self, s: PlaybackSchedule, now: datetime) -> Optional[dict]:
        if s.stop is None or s.id not in self._active:
            return None
        start_date = self._active[s.id]
        stop_date = start_date if s.stop > s.start else start_date + timedelta(days=1)
        stop_at = datetime.combine(stop_date, s.stop)
        key = (s.id, "stop", stop_date)
        if now.replace(second=0, microsecond=0) != stop_at or key in self._fired:
            return None
        self._fired.add(key)
        del self._active[s.id]
        self._last_volume.pop(s.id, None)
        if self.controller:
            self.controller.stop(s)
        return self._event("stop", s, now)

    @staticmethod
    def _event(kind: str, s: PlaybackSchedule, now: datetime, **extra: object) -> dict:
        return {"kind": kind, "schedule_id": s.id, "schedule_name": s.name,
                "at": now.isoformat(timespec="seconds"), **extra}
