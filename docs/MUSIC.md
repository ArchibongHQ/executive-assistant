# Music connect + scheduling

Playlists from Spotify and Apple Music in one registry, plus scheduled
playback: "play this playlist at 07:00 on weekdays, ramp volume
10 → 55 over 15 minutes, on the living-room speaker."

Module: `src/music.py` (stdlib only). Parsing, registry and scheduling
never touch the network; thin fetch wrappers are the only network
surface. Tokens are read from environment variables **named in config**
— token values never live in config files, code, or the repo.

## Connect Spotify

1. Create an app at developer.spotify.com/dashboard (free). Note the
   Client ID; add a redirect URI (e.g. `http://localhost:8765/callback`).
2. Run the OAuth authorisation-code flow (`SpotifyAdapter.authorize_url`
   builds the URL). Scopes requested:
   `playlist-read-private`, `playlist-read-collaborative`,
   `user-read-playback-state`, `user-modify-playback-state`,
   `user-read-currently-playing`.
3. Exchange the code for access + refresh tokens **in the host app's
   secure store**. Export the access token as `SPOTIFY_ACCESS_TOKEN`
   (or name another env var in config). Refresh before expiry; this
   module never sees the client secret.
4. Verify: `SpotifyAdapter().connected` is true and
   `fetch_playlists()` / `fetch_devices()` return your data.

Endpoints used (Web API): `/me/playlists`,
`/playlists/{id}/tracks`, `/me/player/devices`, `/me/player/play`,
`/me/player/pause`, `/me/player/volume`, `/me/player/queue`,
`/me/player/currently-playing`.

### Spotify honest limits

- **Playback control requires Spotify Premium** on the account, and an
  active/available Connect device. Free accounts can read playlists
  but cannot be remote-controlled via the API.
- Playback starts on a device that is already awake/available; the API
  cannot power on a sleeping speaker or phone app that is fully closed.
- Access tokens expire after 1 hour; the host must refresh them.
- Development-mode apps are limited to allowlisted users until Spotify
  grants extended quota — fine for personal use, a step to plan for
  if other people will connect their own accounts.

## Connect Apple Music

1. Requires a **paid Apple Developer Program membership** (99 USD/year)
   to create a MusicKit identifier and key, then sign a developer
   token (JWT, ES256) with that key. There is no free route to a
   developer token.
2. The user authorises via MusicKit JS (web) or native MusicKit (iOS/
   macOS) to mint a **user token** for library access; the subscriber
   needs an active Apple Music subscription for full-track playback.
3. Export both: `APPLE_MUSIC_DEVELOPER_TOKEN` and
   `APPLE_MUSIC_USER_TOKEN` (or rename in config). Developer token
   alone = catalog search only (`catalog_only`); both = library access.
4. Verify: `AppleMusicAdapter().connected` and
   `fetch_library_playlists()`.

Endpoints used: `/me/library/playlists`,
`/me/library/playlists/{id}/tracks`, `/catalog/{storefront}/search`.

### Apple Music honest limits

- **Paid developer token is mandatory** — budget for the Apple
  Developer Program before promising this connection.
- **No server-side remote playback control** equivalent to Spotify
  Connect: playback happens inside MusicKit JS / a native app session
  on the user's device. Scheduling therefore means "the dashboard/app
  on that device starts playback at the scheduled time", not "the
  server pushes play to a speaker". AirPlay/HomePod targeting is
  chosen by the user in the OS, not by this API.
- User tokens can be revoked by the user at any time; handle
  re-authorisation as a normal reconnect flow.
- Library playlist track counts come from the relationships payload;
  very large playlists need pagination (`next` links) — not yet wired.

## Unified registry

`PlaylistRegistry` merges providers under stable keys
(`spotify:<id>`, `apple_music:<id>`, `local:<id>`), with search across
names/descriptions and an honest `status()` that reports
`connected: false` until tokens actually exist. Schedules reference
playlists by registry key, so a schedule survives provider re-syncs.

## Scheduling

`MusicSchedule`: playlist key, `HH:MM` local time, days
(`mon`…`sun`), device id (empty = provider's active/default device),
volume start/end percent, ramp minutes (linear, `volume_at()`),
optional fade-out and duration, shuffle, enabled flag.

- `next_run(now)` — next start strictly after `now`, weekday-aware.
- `find_conflicts(schedules, horizon_days, now)` — overlapping windows
  on the same device (empty device conflicts with the default).
  Schedules without a duration are assumed to run up to 4 hours for
  conflict purposes; that assumption is stated here, not hidden.
- `upcoming(schedules, now)` — soonest-first list for a dashboard.
- Schedules serialise with `to_dict()` / `from_dict()` for storage.

### Presets (generic, user picks time + playlist)

| Preset | Behaviour |
|---|---|
| `wake` | Weekdays, volume 10 → 55 over 15 min, stops after 60 min |
| `focus` | Flat volume 35, shuffle, 120 min |
| `wind_down` | Volume 40 → 15 over 30 min, 10 min fade-out, 90 min |

## Coordinator wiring (not in this slice)

- MCP tools: `music_status`, `music_playlists`, `music_schedule_add`,
  `music_schedule_list`, `music_play_now` (play-now is a write action:
  owner approval / token gate per house rules).
- A heartbeat tick checks `upcoming()` and fires due schedules:
  Spotify via `PUT /me/player/play` + volume steps during the ramp;
  Apple Music via the client session; local files via the player slice.
- Dashboard: provider connection cards with honest not-connected
  states, playlist picker, schedule editor with conflict warnings
  from `find_conflicts()` before saving.
- Volume ramps need a stepper (one volume call per minute is plenty);
  respect each device's `supports_volume` flag.
