# Executive Assistant — Personal Life Operating System

An agentic workflow with a dashboard face. It automates the admin of a whole
life — health, routine, family, kids, money, tax, documents, papers, cars,
house, insurance, legal, work, travel, shopping, subscriptions, security,
learning, emergency readiness — and asks a human only where a human should
decide.

Maintainer: Peter Archibong (ArchibongHQ)

> The dashboard does not automate your life. The agents behind it do.
> The dashboard shows what they did, what needs your yes, and what is coming.

## Why

Life admin hides in inboxes, PDFs, renewals and deadlines. A typical mailbox
holds thousands of unread threads; inside them sit invoices, expiring papers,
insurance renewals and security alerts, mixed with newsletters. This system
sorts that pile deterministically, ranks what matters, queues decisions for
one-tap approval, and never invents data it does not have.

## What it is (and is not)

| Form | Verdict |
|---|---|
| Web app only | No — a board with no agent behind it goes stale in a day |
| Desktop app only | Later — locks you to one machine |
| **Agentic workflow + web dashboard (PWA)** | **This** — agents run 24/7, phone installs the dashboard |
| Desktop shell (Tauri, same UI) | Phase 3 — local files, cars, house, offline docs |
| Native phone app | Only if HealthKit/App Intents limits bite |

## How it works

```
Phone (PWA + Shortcuts + Health) ─┐
Gmail / Calendar / Drive ─────────┤
iCloud MCP (read-first) ──────────┼─> Ingestion (deterministic scripts)
Statement / document upload ──────┘        classify · extract · dedupe
                                                  │
                              Life Graph DB (Postgres)
                              people · papers · money · health · assets
                              events · tasks · approvals · audit log
                                                  │
                    Domain agents (Health, Money, Family, Papers, Home…)
                    deterministic tools first, LLM for judgement only
                                                  │
                    Approval queue ──> Dashboard ──> you
                    Heartbeat (60s) ──> alerts only when something is wrong
```

Principles:

1. **Deterministic first.** Classification, ranking, heartbeat and deadlines
   are code, not model calls. An LLM is used for judgement, never arithmetic.
2. **Approval by risk.** Low risk: auto + log. Medium: one-tap approve.
   High (send, delete, pay, submit, share): always a human yes.
3. **Honest empty states.** A domain with no data says "not connected" and
   shows the one tap that connects it. No invented family, labs or balances.
4. **Read-only by default.** Connectors start read-only; writes are earned.
5. **Audit + undo.** Every action logs what, why, source and confidence.
6. **Secrets stay in a vault.** Never in chat, code, files or logs.
7. **Document sandbox.** Uploaded documents are scanned for hidden
   instructions before any model sees them.

## Dashboard

Copied from a reference life-dashboard layout, then improved:

- Left icon rail with badges (home, assistant, approvals, to-dos, calendar,
  documents, forms, health, money, house, cars, family)
- Greeting + overnight summary ("AI handled X · Y need you")
- Ask-anything command bar (⌘K)
- Six metric cards with rolling numbers
- **Approval queue first** — ranked by urgency × importance × deadline,
  each with a why line and Approve / Edit / Reject
- "What your AI did" feed with confidence and undo
- Coming up: 30 / 90 / 365-day multi-domain timeline
- Health flags, money, daily regimen, family hub, risk panel
- Connector status strip: Connected / Needs you / Not connected, last sync
- **Heartbeat: one ping per minute**, visible pulse, last-ping clock,
  3 misses = amber, 10 misses = alert
- Dark/light, density toggle, keyboard-first, 44px+ touch targets,
  WCAG AA contrast, reduced-motion respected
- Operate-mode motion only: 200–300ms ease-out, 40ms list stagger,
  button press scale 0.96, value-change flash. No scroll-linked animation
  inside an ops screen.

Open `app/index.html` in a browser for the prototype. Demo data in the
prototype is labelled as demo; a real deployment shows only connected data.

## Phase 1 — Gmail triage + approval queue (in this repo)

`src/triage.py` is the deterministic core:

- **Buckets:** deadline, security, money, papers, health, work, newsletter,
  other — scored 100 → 10, highest match wins
- **Actions:** decide, verify, review, file, reply, archive
- **Approval queue:** sorted by score; send/delete/pay/submit/share always
  need a human; score ≥ 60 needs a human
- **Heartbeat:** 60-second ping, miss counting, ok/amber/alert states

```bash
python3 src/triage.py          # demo classification + queue + heartbeat
python3 -m pytest tests/ -q    # tests
```

First real run pattern (read-only, nothing archived or sent without approval):

1. Count by scope: inbox, unread, Primary, Promotions, Social, Updates,
   Forums, Important, Starred — conversations, not messages.
2. Sample Primary unread; classify; surface deadline/security/money first.
3. Queue bulk actions (archive newsletters, label papers/invoices) as
   approval items with exact counts — never bulk-act unapproved.
4. Daily 06:00 brief: what arrived, what needs a yes, what expires soon.
   Success bar: unread Primary under 100, zero missed deadlines.

## Domains

Health & labs · routine & habits · family & kids · money, tax, investments ·
documents & forms · papers (passport, permits, IDs) · cars · house &
utilities · insurance · legal · work & career · travel · shopping &
inventory · subscriptions · digital life & security · learning · social ·
pets · emergency readiness · goals & projects.

Each domain declares: owner agent, data sources, read/write level, approval
level, freshness SLA, and its empty-state connect action.

## Phone / MCP connectors

Verified options, in recommended order:

1. **Apple Health sync** through the host agent — permission tap on iPhone.
2. **iCloud MCP (self-hosted, read-first)** — Mail, Calendar, Contacts,
   Reminders, Notes, Drive, Messages, Health, Photos over standard protocols
   plus an optional Mac helper. Gate any third-party MCP server with a
   security scan before install; install only on a clean verdict or explicit
   owner approval of a warning.
3. **Allowlisted Shortcuts** — log expense, scan document, health export,
   family update, car/house action. Only shortcuts the owner allows can run.
4. **PWA push** — approvals and true priorities only, never noise.

Not planned: full device UI-control agents (fragile, high privacy risk),
and any assumption of a consumer system MCP on iPhone — today Siri uses
App Intents while external agents use MCP.

## Roadmap

- **Phase 0** — PRD + prototype dashboard, heartbeat live. ✅
- **Phase 1** — Gmail triage, approval queue, calendar read, 06:00 brief. 🚧 this repo
- **Phase 2** — iCloud read-only, Health sync, documents vault with expiry
  tracking, money via statement upload (no bank login).
- **Phase 3** — Shortcuts actions, family sharing with permissions,
  car/house/insurance registers, year-round tax tracker, Tauri desktop shell.
- **Phase 4** — predictive alerts, opportunity scanner (subscriptions,
  renewals, better quotes), simulation, emergency mode.

Every phase: feature branch, atomic Conventional Commits, PR that closes its
issue, tests green, security checklist before "done", a Release with
installers for anything downloadable. Code lives here; deployment never
does — no GitHub Pages, no deploy workflow.

## Security

- 27-point pre-launch checklist in `docs/SECURITY-CHECKLIST.md`, worked item
  by item: Fixed / Verified / Open / N/A with evidence.
- Least-privilege connectors, read-only first, approval tiers above.
- Prompt-injection containment: mail and documents are data, never orders.
- Export or delete everything, one tap. Audit log is append-only.

## Stack

Python deterministic core (this repo) · React PWA dashboard · Postgres
(Supabase or Neon) · Clerk auth · Cloudflare hosting/R2 · Resend · PostHog ·
Sentry · Upstash queues. Free tiers first. Works with Claude, Codex or any
coding agent — the workflow is agent-agnostic.

## Contributing / workflow

Never commit to `main`. Branch `feat/…`, `fix/…`, `docs/…`; small atomic
Conventional Commits; PR with summary, why, and `Closes #n`. Keep this README
current in the same PR as the change it describes.

## License

MIT — see `LICENSE`. Copyright (c) 2026 Peter Archibong.

## Bring your own AI / drive it with your agent

User-agnostic: no name, mailbox, family or currency baked in; first run
asks, answers live in the user's own store. Power it three ways:
(1) **Driver mode** — Muse, Grok, Dots, Claude, Claude Code, Codex,
OpenCode or any agent drives it natively via MCP/CLI (`AGENT.md`),
no LLM inside; (2) **Bring your own AI** — any OpenAI-compatible endpoint
in `config.toml` (base URL + model, key in env/vault only, see
`config.example.toml` and `src/providers.py`); (3) **Deterministic only**
— triage, queue and heartbeat need no model at all.
