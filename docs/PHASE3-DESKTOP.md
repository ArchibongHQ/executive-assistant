# Phase 3 — Desktop shell + hosted dashboard (Issue #5)

One UI, two homes. `app/index.html` is a single self-contained file (no
external assets, no build step) that runs as:

1. **Hosted dashboard (Space-ready)** — serve the file as-is; it is the
   phone-installable face of the agentic workflow.
2. **Tauri desktop shell** — `src-tauri/` wraps the same file for local
   files, offline documents, car/house registers and OS-keychain secrets.

## Dashboard (this pass)

Operate-mode ops screen, motion only where it carries information:

- Left icon rail with approval badge; greeting + overnight summary;
  ask-anything bar (⌘K)
- Six metric cards, rolling numbers (600ms ease-out count-up)
- **Approval queue first** — Approve / Edit / Reject, why-line, risk chip;
  decisions update the metric + rail badge with a value-change flash and
  prepend to the activity feed (demo-local until wired to the approval API)
- "What your AI did" feed with undo; 30/90/365-day coming-up timeline
- Honest empty states: Health / Money / Family say "not connected" with
  the one action that connects them — no invented people, labs or balances
- Connector strip: connected / needs you / not connected
- **Heartbeat:** visible pulse, last-ping clock, 60-second countdown
  (production: server ping; 3 misses amber, 10 misses alert)
- Light + dark (system default, stored toggle), 44px+ touch targets,
  keyboard focus visible, WCAG-minded contrast
- Motion rules honoured: 200–300ms ease-out, 40ms list stagger, button
  press scale 0.96, value-change flash, **no scroll-linked animation**,
  reduced-motion = gentler (travel/pulse removed, state still readable)
- All sample content labelled **DEMO**; the ask bar answers honestly that
  no AI is connected in the static page

## Wiring still to do (needs backend, not this scaffold)

- Approval decisions → approval API with owner token (write tools stay
  token-gated, same rule as the MCP surface)
- Metrics / feed / timeline → Life Graph API; heartbeat → server ping
  endpoint instead of the client timer
- Ask bar → bring-your-own-AI endpoint (any OpenAI-compatible) or the
  driving agent; deterministic answers for counts/deadlines, model only
  for judgement
- PWA manifest + service worker for phone install and push (approvals and
  true priorities only)

## Desktop shell

See `src-tauri/README.md` for prerequisites, `cargo tauri dev/build`,
per-OS installer outputs (`.msi`/`.exe`, `.dmg`/`.app`, `.deb`/`.AppImage`),
signing/notarization gates, and the least-privilege capability posture.
Icons are generated from one 1024×1024 source PNG at first build; the
scaffold intentionally ships no icon binaries.

## Risks / open items

- **Not compiled yet:** this staging pass had no Rust build; first
  `cargo tauri build` per OS is the proof, plus icon generation.
- **Unsigned installers** trip SmartScreen/Gatekeeper — signing is a
  distribution gate, not an afterthought.
- **Inline script/style** in the single file forces `'unsafe-inline'` in
  the Tauri CSP. Acceptable while the file has zero external assets and
  escapes all rendered data; revisit if the UI splits into modules.
  Note: queue/feed rendering uses `innerHTML` with first-party demo
  strings only — before real data lands, switch to `textContent`/escaping
  so mail/document text can never inject markup.
- **Static hosted page holds no secrets:** anything real (tokens, mailbox
  data) must come from the backend API, never be baked into the file.
