# Voice Assistant for Notifications

Spoken announcements for the things that matter, approvals, deadlines,
health, money, headlines, under the owner's control: opt-in, per-category,
with quiet hours. Nothing speaks until the owner turns it on.

## Plan

| Phase | Scope | Status |
|---|---|---|
| 1. Core (this slice) | `src/voice.py`: settings, priority queue, dedupe, quiet-hours defer, templates, three TTS backend payload builders. Stdlib only, no audio, no network. | Built, tested |
| 2. Dashboard wiring | Settings panel + `speechSynthesis` playback in the web dashboard; queue fed by approval/deadline/news events; "test voice" button; mute-all control. | Next |
| 3. Desktop shell | System TTS (`say` / `espeak-ng` / SAPI) via the Tauri shell, executed with `shell=False` from the argv this module builds. | Planned |
| 4. Cloud/local neural TTS | Optional OpenAI-compatible `/audio/speech` endpoint (hosted or local, e.g. a self-hosted engine) for natural voices; audio cached, never re-fetched for repeats. | Planned |
| 5. Voice input | Push-to-talk commands ("approve", "snooze", "read headlines") routed through the same approval queue, voice can request, never bypass, an approval. | Planned, gated on owner approval |

Design rules carried through every phase: deterministic queueing (no model
decides what speaks), read-only by default, every spoken item also exists as
text in the dashboard, and urgent means urgent, only URGENT items in the
approval/deadline/system categories may break quiet hours.

## Usage

```python
from voice import NotificationVoice, SpeakQueue, announce, render

settings = NotificationVoice(
    enabled=True,                 # opt-in; default is silent
    backend="browser",            # browser | system | openai_tts
    voice="",                     # engine voice name; "" = default
    rate=175,                     # words per minute, clamped 80-400
    volume=1.0,                   # 0.0-1.0
    language="en",                # en, en-NG, fr, yo, ig, ha, ...
    categories=("approval", "deadline", "news"),
    quiet_hours=("22:00", "07:00"),   # local time; overnight supported
)
queue = SpeakQueue(settings)

announce(queue, "approval", {"title": "Archive 12 newsletters", "count": 3})
announce(queue, "deadline", {"title": "Tax filing", "when": "tomorrow 09:00",
                             "urgent": True})
announce(queue, "news", {"headlines": ["Markets steady"], "source": "wire"})

for item in queue.drain():        # priority order, deduped, quiet-hours aware
    payload = render(item, settings, platform="linux")
    # browser:  hand payload to dashboard JS (speechSynthesis)
    # system:   subprocess.run(payload["argv"], input=payload["stdin"], shell=False)
    # openai_tts: POST payload["url"] with key read from env var
    #             payload["api_key_env"] at call time
```

### Settings reference

| Field | Default | Notes |
|---|---|---|
| `enabled` | `False` | Master switch. Off = queue suppresses everything. |
| `backend` | `"browser"` | `browser` (Web Speech), `system` (OS TTS), `openai_tts` (any OpenAI-compatible endpoint). |
| `voice` | `""` | Engine voice name; validated, shell-unsafe characters rejected. |
| `rate` | `175` | Words per minute, clamped 80 to 400. |
| `volume` / `pitch` | `1.0` / `1.0` | Clamped 0 to 1 / 0.5 to 2. |
| `language` | `"en"` | Fixed allowlist incl. `en-NG`, `yo`, `ig`, `ha`. |
| `categories` | all | Subset of `approval, deadline, health, money, news, system, general`. |
| `quiet_hours` | `None` | `("HH:MM", "HH:MM")` local; non-urgent items defer to window end, never drop. |
| `tts_base_url` | OpenAI | Must be https, or localhost for a local engine. |
| `tts_model` | `tts-1` | Passed through to the endpoint. |
| `tts_api_key_env` | `OPENAI_API_KEY` | Environment variable **name** only, the key is never stored in settings, payloads, or logs. |

### Queue behaviour

- **Priority:** URGENT > HIGH > NORMAL > LOW, oldest first within a band.
- **Dedupe:** identical category + normalised text inside 5 minutes speaks once.
- **Quiet hours:** deferred to the end of the window; only URGENT
  approval/deadline/system items bypass.
- **Templates:** `approval`, `deadline`, `health`, `money`, `news` render
  short spoken sentences with sensible default priorities. Money amounts
  arrive pre-formatted from the caller; this module never computes money.
- **Text hygiene:** control characters stripped, whitespace collapsed,
  500-character cap.

### Backend safety

System commands are **argv lists**, never shell strings. Announcement text is
a single argv element (`say`, `espeak-ng`) or stdin (Windows SAPI), so quotes,
semicolons or `$(...)` in a headline cannot become commands. Callers must
execute with `shell=False`. This module itself executes nothing and makes no
network calls, it only builds payloads, which keeps it fully testable
offline.

## Privacy

- **Opt-in and local-first.** Default off; `browser` and `system` backends
  synthesise on-device and send nothing anywhere.
- **Cloud TTS is explicit.** Choosing `openai_tts` sends announcement text
  (which may include approval titles or money summaries) to the configured
  endpoint. The settings UI must say so in plain language before enabling,
  and per-category opt-outs apply, e.g. keep `money` and `health` local
  while `news` uses a cloud voice.
- **No keys in config.** Only the env var name is stored; the key is read at
  call time by the executor and never logged.
- **No recordings.** This slice synthesises speech only; it captures no
  microphone audio. Any future voice-input phase needs separate, explicit
  owner approval and an on-device wake word.
- **Spoken ≠ secret.** Voice carries in a room. Sensitive categories default
  to the same allowlist the owner chose; nothing sensitive is spoken unless
  its category is enabled, and quiet hours still apply.
- **Auditability.** Every announcement has a stable id and exists as text in
  the dashboard first; `queue_status()` exposes counts without leaking text.

## Wiring notes for the coordinator

- MCP/agent tool suggestion: `voice_announce(category, data)` and
  `voice_status()`; settings via existing settings store (`to_dict` /
  `from_dict` round-trip).
- Dashboard: play `browser_payload` via `speechSynthesis`; respect
  `prefers-reduced-motion` neighbours, voice is opt-in, so no autoplay
  surprises; browsers require a user gesture before first speech, so arm
  playback from the settings toggle.
- Heartbeat/brief integration: morning brief can enqueue one `news` and one
  `deadline` summary instead of reading the whole board aloud.
