# Native VLC Player

Play music from local files and streams, and automate playback on a
schedule: start a playlist at a set time, stop it at a set time, and ramp
the volume up gently (a wake-up playlist that starts quiet) or down.

The player core is `src/player.py`, Python standard library only. It does
not bundle VLC. It detects a system install and drives it through VLC's
own control interfaces, so playback is the real VLC engine, not a
reimplementation.

## How it works

| Piece | What it does |
| --- | --- |
| `detect_vlc()` / `detect_fallbacks()` | Finds VLC (PATH + well-known locations per OS), else mpv, else ffplay. Pure lookup, executes nothing. |
| `player_status()` | Dashboard-shaped status. No player installed means `not_connected`, stated plainly. |
| `LibVlcInterface` | libvlc through ctypes, loaded lazily. If the shared library cannot load, `available` is False, `error` says why, and calls raise `PlayerUnavailable`. |
| `build_rc_command()` / `send_rc_command()` | VLC RC interface commands as pure data (play, pause, stop, next, previous, add, enqueue, volume, seek, goto, rate), plus a localhost sender. |
| `build_http_request()` / `send_http_request()` | VLC HTTP interface requests (`/requests/status.xml?command=...`). The password only forms the auth header and is redacted from `repr`. |
| `build_launch_command()` | argv to start VLC with the RC or HTTP interface bound to `127.0.0.1` only. |
| `PlayerQueue` | Ordered queue: add, insert, remove, move, jump, next/previous, repeat off/all/one, seeded shuffle that plays every track once before repeating. |
| `scan_media_library()` | Finds audio files (mp3, flac, wav, ogg, opus, m4a, aac, wma, aiff and more) under chosen folders. Missing folders are skipped. |
| `parse_m3u()` / `write_m3u()` | M3U and extended M3U playlists, including relative paths. |
| `PlaybackSchedule` + `ScheduledPlaybackEngine` | Deterministic scheduler. `tick(now)` once a minute fires start, stop and volume-ramp steps exactly once each. |

Volume note: VLC's interfaces use 0 to 512 where 256 is 100%.
`percent_to_vlc_volume()` and `vlc_volume_to_percent()` convert both ways;
the public API always speaks percent (0 to 200, so boost above 100% works).

## Install VLC

The player needs one of these installed on the machine that makes sound:

- **Windows:** download the installer from <https://www.videolan.org/vlc/>
  and install normally. Detection checks
  `C:\Program Files\VideoLAN\VLC\vlc.exe` and the `(x86)` folder.
  Or with winget: `winget install VideoLAN.VLC`.
- **macOS:** download the `.dmg` from <https://www.videolan.org/vlc/> and
  drag VLC to Applications. Detection checks
  `/Applications/VLC.app`. Or with Homebrew: `brew install --cask vlc`.
- **Linux (Debian/Ubuntu):** `sudo apt install vlc`. Fedora:
  `sudo dnf install vlc`. Arch: `sudo pacman -S vlc`. Detection checks
  `/usr/bin/vlc`, `/usr/local/bin/vlc`, the snap and flatpak paths, then
  `PATH` (`vlc`, then headless `cvlc`).

Fallbacks if VLC is absent: `mpv` (full queue control via its own IPC is
future work; launch + volume work today) and `ffplay` (single-stream,
no queue). `player_status()` reports which one is active.

## Scheduling examples

A schedule is plain data and round-trips through JSON
(`PlaybackSchedule.to_dict()` / `from_dict()`):

```json
{
  "id": "morning",
  "name": "Morning playlist",
  "tracks": [
    {"uri": "/music/morning/one.mp3", "title": "One", "duration_s": 213, "source": "local"},
    {"uri": "https://example.com/radio.mp3", "title": "Radio", "duration_s": null, "source": "stream"}
  ],
  "start_time": "06:30",
  "stop_time": "07:30",
  "days": [0, 1, 2, 3, 4],
  "volume_start": 20,
  "volume_end": 60,
  "ramp_minutes": 10,
  "enabled": true
}
```

That reads as: weekdays (Monday is 0) at 06:30 start the playlist at 20%
volume, ramp to 60% over 10 minutes, stop at 07:30. More shapes:

- **Sleep timer:** `start_time: "22:00"`, `stop_time: "00:30"`, a stop
  earlier than the start is understood as after midnight. Ramp down with
  `volume_start: 50`, `volume_end: 10`, `ramp_minutes: 30` (the ramp runs
  from the start; a fade-out ending at the stop time is future work).
- **Every day:** `"days": []` means all seven days.
- **Instant volume:** `"ramp_minutes": 0` jumps straight to `volume_end`.
- **No stop:** omit `stop_time` and playback runs until the playlist ends
  or someone stops it.

Driving the engine:

```python
from datetime import datetime
from player import PlaybackSchedule, ScheduledPlaybackEngine, Track

schedule = PlaybackSchedule(
    id="morning", name="Morning playlist",
    tracks=[Track(uri="/music/morning/one.mp3")],
    start_time="06:30", stop_time="07:30",
    days=frozenset({0, 1, 2, 3, 4}),
    volume_start=20, volume_end=60, ramp_minutes=10,
)
engine = ScheduledPlaybackEngine([schedule], controller=my_controller)
events = engine.tick(datetime.now())  # call about once a minute
```

`my_controller` is any object with `play_playlist(tracks, volume, schedule)`,
`stop(schedule)` and `set_volume(percent, schedule)`. The production
adapter launches VLC with `build_launch_command()` and sends
`build_rc_command()` lines; tests use a fake that records calls, which is
why the whole scheduler is testable with no VLC and no sound. `tick()`
also returns the events it fired (`start`, `volume`, `stop`) for the
dashboard and audit log. If the machine was asleep through a start
minute, that start is **not** replayed late, the log stays honest about
what actually played.

## Native embedding in the Tauri desktop app (plan)

The desktop shell is Tauri (see the `src-tauri/` scaffold). Three ways to
get real VLC playback inside it, in order of preference:

1. **Sidecar process (recommended first).** The app detects the system
   VLC with the same rules as `detect_vlc()`, launches it headless
   (`--no-video`, RC interface on `127.0.0.1`) as a child process, and
   sends RC commands from Rust. The webview shows queue, schedule and
   now-playing state; audio comes from VLC. No native video surface is
   needed for music. If VLC is missing, the UI shows the install steps
   above instead of a broken player.
2. **libvlc through Rust FFI.** The `vlc` crate (or direct FFI to
   libvlc) gives in-process control and, later, an embedded video
   surface via `libvlc_media_player_set_hwnd` / `set_nsobject` /
   `set_xwindow`. More power, more platform glue: the native window
   handle differs per OS and webview compositing fights embedded video.
   Only worth it if video playback inside the app becomes a requirement.
3. **Webview audio element.** Fine for a preview beep, wrong for a music
   library: codec coverage is whatever the webview ships, no gapless
   queue control, no system media keys. Not the player; at most a
   fallback for short notification sounds.

Scheduling in the desktop app: the same `tick(now)` design ports to a
Rust timer task, or the Python engine keeps running as the automation
core and the desktop app is a window onto it. Either way the rule holds:
schedules fire only while the app (or its background service) is running.
For playback that must survive the app being closed, register an OS-level
job (Task Scheduler / launchd / systemd user timer) that launches VLC
with the playlist, that is a deliberate, visible automation, not a
hidden daemon.

### Licensing, plainly

VLC itself is GPLv2-or-later; libvlc is LGPLv2.1-or-later. Detecting and
driving a VLC the user installed themselves raises no redistribution
duties. **Bundling** the VLC binary or libvlc inside an installer does:
GPL/LGPL obligations (licence text, source offer, relinkability for
LGPL) attach to whoever ships it. The plan therefore ships detection,
not binaries, until someone deliberately takes on that compliance work.

## Honest limits

- **No DRM catalogue playback.** Spotify, Apple Music and similar
  services stream encrypted audio that VLC cannot and must not decrypt.
  This player handles local files and streams the user is entitled to
  play. Connecting those services for playlist *metadata* is a separate
  slice; pressing play on their catalogue happens in their own apps.
- **The host must be awake and running.** Schedules do not fire while
  the machine sleeps or the app is closed, and missed starts are not
  replayed. See the OS-job note above for must-run playback.
- **RC interface has no authentication.** It is bound to `127.0.0.1`
  only, never a LAN address. The HTTP interface has a password, but a
  password passed in argv is visible in the process list; prefer RC on
  localhost, or set the HTTP password in VLC preferences.
- **Ramp granularity is one minute**, matching the tick. Volume steps
  land on whole minutes; there is no per-second fade yet.
- **Fade-out before stop is not implemented.** The ramp runs from the
  start. A sleep-timer fade ending at `stop_time` is the natural next
  step and fits the same tick design.
- **mpv/ffplay are launch-level fallbacks today.** Queue and schedule
  control assume VLC's RC/HTTP interfaces. mpv's JSON IPC could reach
  parity later; ffplay cannot.
- **Now-playing metadata** (title, position, duration) comes from the
  HTTP `status` request or RC `status` reply parsing, which is not wired
  yet. The queue knows what it asked VLC to play; it does not yet read
  back what VLC reports.
- **Detection is not a version check.** A very old VLC may lack flags
  used here (`--rc-quiet`, HTTP `in_enqueue`). Failures surface as
  command errors, not silent success.
