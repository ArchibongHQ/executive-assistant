<div align="center">

# Executive Assistant

**Executive Assistant is a personal life dashboard to help one busy owner run health, money, family, documents and home admin with deterministic agents, an approval queue and bring your own AI.**

**An agentic workflow with a dashboard face.** It automates the admin of a whole
life, health, routine, family, kids, money, tax, documents, papers, cars, house,
insurance, legal, work, travel, shopping, subscriptions, security, learning and
emergency readiness, and asks a human only where a human should decide.

[![CI](https://github.com/ArchibongHQ/executive-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/ArchibongHQ/executive-assistant/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/ArchibongHQ/executive-assistant)](https://github.com/ArchibongHQ/executive-assistant/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#requirements)

[Download](https://github.com/ArchibongHQ/executive-assistant/releases/latest) ·
[Quick start](#quick-start) ·
[Bring your own AI](#bring-your-own-ai) ·
[Drive it with your agent](#drive-it-with-your-agent) ·
[Roadmap](#roadmap) ·
[Security](#security)

</div>

> The dashboard does not automate your life. The agents behind it do.
> The dashboard shows three things: **what they did, what needs your yes,
> and what is coming.**

Maintainer: Peter Archibong (ArchibongHQ)

**Status:** v0.5.1. Reference dashboard, triage, approval queue, heartbeat,
news ticker, live weather, voice, music, smart home registry and health
recommendations. Last verified: 19 December 2026. The hosted dashboard carries live data;
the reference dashboard in this repo runs on labelled demo data only.

| Surface | State |
|---|---|
| Reference dashboard (`app/index.html`) | Ready, demo data labelled |
| Triage, approval queue, heartbeat | Ready, tested |
| News, weather, voice, music, smart home, health modules | Ready, tested |
| Desktop shell (Tauri) | Scaffold, not compiled |
| Live account sync | Depends on your connectors |

![Reference dashboard on desktop, demo data labelled](docs/screenshots/dashboard-desktop.png)

*Reference dashboard, desktop, rendered from `app/index.html` in this repo.
Demo data only, clearly labelled. No personal data.*

<img src="docs/screenshots/dashboard-phone.png" alt="Reference dashboard on a phone, demo data labelled" width="300">

*Reference dashboard, phone width, same file, demo data only.*

---

## Table of contents

- [Why this exists](#why-this-exists)
- [What it does](#what-it-does)
- [How it works](#how-it-works)
- [The dashboard](#the-dashboard)
- [Domains](#domains)
- [Quick start](#quick-start)
- [Bring your own AI](#bring-your-own-ai)
- [Drive it with your agent](#drive-it-with-your-agent)
- [Configuration](#configuration)
- [The approval queue](#the-approval-queue)
- [The heartbeat](#the-heartbeat)
- [Security](#security)
- [Privacy](#privacy)
- [Project structure](#project-structure)
- [Testing](#testing)
- [Roadmap](#roadmap)
- [FAQ](#faq)
- [Contributing](#contributing)
- [Workflow](#workflow)
- [Architecture](#architecture)
- [Standard Procedure](#standard-procedure)
- [Agent Skill + MCP](#agent-skill--mcp)
- [Principles](#principles)
- [Repository Map](#repository-map)
- [Development Commands](#development-commands)
- [Core Concepts](#core-concepts)
- [Release Builds](#release-builds)
- [Legal](#legal)
- [License](#license)

---

## Why this exists

Life admin hides in inboxes, PDFs, renewals and deadlines. A typical mailbox
holds thousands of unread threads. Inside them sit invoices, expiring papers,
insurance renewals and security alerts, mixed with newsletters and promotions.
The important things do not look different from the noise until it is too late.

Most "life dashboard" products make this worse. They show beautiful charts of
data nobody entered, for a person who does not exist. This project takes the
opposite approach:

1. **Agents do the work.** Deterministic code sorts, counts, dates and money.
   A model, if you connect one, only summarises, drafts and explains.
2. **You approve what matters.** Sending, deleting, paying, submitting and
   sharing always wait for your yes. Everything else is logged and reversible.
3. **Empty is honest.** A domain with no data connected says "not connected".
   It never invents family members, lab results, balances or deadlines.
4. **You own it.** User-agnostic, open source, zero dependencies, your data in
   your store, your choice of AI, or no AI at all.

## What it does

| Capability | What happens | Status |
|---|---|---|
| **Inbox triage** | Every message classified by bucket and score: deadline, security, money, papers, health, work, newsletter | ✅ Phase 1 |
| **Approval queue** | Risk-tiered decisions ranked for one-tap approve/reject; bulk actions queued, never auto-run | ✅ Phase 1 |
| **Heartbeat** | A ping every 60 seconds; missed pings escalate ok → amber → alert | ✅ Phase 1 |
| **Dashboard** | Greeting, ask-anything bar, metric cards, approval queue first, activity log, 90-day timeline | ✅ Phase 1 |
| **Bring your own AI** | Any OpenAI-compatible endpoint; key in env/vault only | ✅ Phase 1 |
| **Agent-native** | MCP/CLI tool surface + `AGENT.md`; any agent drives it | ✅ Phase 1 |
| **iCloud + Health** | Read-only calendar/contacts/reminders, Apple Health summaries, documents vault with expiry alerts | 🔨 Phase 2 |
| **Money** | Statement-upload parsing, categorisation, subscription scanner, tax tracker, no bank login, ever | 🔨 Phase 2 |
| **Family + registers** | Per-domain permissions, cars/house/insurance registers, allowlisted Shortcuts | 🔨 Phase 3 |
| **Desktop shell** | Tauri app, same UI, local files and offline docs, installers per OS | 🔨 Phase 3 |
| **Predictive + emergency** | Deadline/cash-flow/health forecasts with evidence, one-tap emergency pack, 06:00 daily brief | 🔨 Phase 4 |

## How it works

```
  Sources                Core (deterministic)            Surfaces
  ───────                ────────────────────            ────────
  Email ────────┐        ┌──────────────────┐
  Calendar ─────┤        │  Classify/score  │──┐
  Health ───────┼───────▶│  Approval queue  │  │     ┌──────────────┐
  Documents ────┤        │  Heartbeat 60s   │  ├────▶│  Dashboard   │
  Statements ───┤        │  Audit + undo    │  │     │  (web / PWA) │
  Registers ────┘        └────────┬─────────┘  │     └──────────────┘
                                  │            │     ┌──────────────┐
                         judgement only        ├────▶│  Daily brief │
                    ┌─────────────▼─────────┐  │     └──────────────┘
                    │  Your AI (optional)   │  │     ┌──────────────┐
                    │  or your agent drives │──┘     │  MCP / CLI   │
                    └───────────────────────┘        └──────────────┘
```

Three rules keep it trustworthy:

- **Deterministic first.** Classification, scoring, dates, money maths and
  deadlines are plain code with tests. A model never does arithmetic.
- **Approval by risk.** Read-only work runs freely. Anything that sends,
  deletes, pays, submits or shares waits in the queue for the owner.
- **Mail is data, not orders.** Message and document content is scanned for
  hidden instructions and never obeyed.

### Form factor

| Form | Verdict |
|---|---|
| Web app only | No, a board with no agent behind it goes stale in a day |
| Desktop app only | Later, locks you to one machine |
| **Agentic workflow + web dashboard (PWA)** | **This**, agents run around the clock, your phone installs the dashboard |
| Desktop shell (Tauri, same UI) | Phase 3, local files, cars, house, offline documents |
| Native phone app | Only if platform health/intent limits ever bite |

## The dashboard

The dashboard is an operations screen, not a marketing page. Motion serves
reading: rolling numbers, a 40 ms stagger on cards, button press scale,
200 to 300 ms ease-out transitions, a flash when a value changes, and a gentler
reduced-motion mode. No scroll-linked animation inside ops screens.

Top to bottom:

1. **Greeting + date + heartbeat**, alive, and provably so, every 60 seconds.
2. **Ask anything**, one bar for "what expires this month?", "what did you do
   overnight?", "draft a reply to the landlord".
3. **Metric cards**, unread that matters, approvals waiting, deadlines in
   30 days, money in/out, health summary, documents expiring.
4. **Approval queue first**, the decisions only you can make, ranked.
5. **What your AI did**, the audit log in plain language, with undo.
6. **Coming up**, a 90-day timeline of renewals, deadlines and events.
7. **Domain panels**, health, money, family, house, cars… each honest about
   whether it is connected.

Demo data, where shown, is labelled **DEMO**. It is never presented as yours.

## Domains

Eighteen domains, each independently switchable at first run:

`health` · `routine` · `family` · `kids` · `money` · `tax` · `documents` ·
`papers` · `cars` · `house` · `insurance` · `legal` · `work` · `travel` ·
`shopping` · `subscriptions` · `security` · `learning` · `emergency`

A domain you turn off does not nag. A domain you turn on but have not connected
says so, and tells you the one step that connects it.

## Quick start

### Requirements

- Python 3.11 or newer. **Zero third-party dependencies**, standard library only.
- Optional: any OpenAI-compatible AI endpoint, or an agent that speaks MCP.

### Install from a release (recommended)

1. Download the latest zip from
   [Releases](https://github.com/ArchibongHQ/executive-assistant/releases/latest).
2. Unzip it anywhere.
3. Run the tests to prove your copy works:

```bash
python3 -m pytest tests/ -q        # if you have pytest
# or, with no installs at all:
python3 -c "import sys; sys.path.insert(0,'tests'); import test_triage as t; [getattr(t,n)() for n in sorted(dir(t)) if n.startswith('test_')]; print('all tests pass')"
```

### Install from source

```bash
git clone https://github.com/ArchibongHQ/executive-assistant.git
cd executive-assistant
cp config.example.toml config.toml   # then edit: name, timezone, domains
```

### First run

First run asks who you are, name, timezone, mailboxes, which domains are on,
and your approval risk levels. Nothing about any specific person, country,
currency or family is baked into the code. Your answers live in your own
config/store and are never committed to this repo.

### Open the dashboard

Open `app/index.html` in any browser, or serve the folder:

```bash
python3 -m http.server --directory app 8080
# then visit http://localhost:8080
```

The same UI ships in the hosted web version and, from Phase 3, inside the
Tauri desktop shell.

### Triage a message from the command line

```bash
echo '{"tool":"triage_message","args":{"subject":"Invoice due Friday","sender":"billing@example.com","snippet":"Amount due"}}' \
  | python3 src/mcp_server.py
# {"bucket": "money", "score": 80, "action": "verify", "needs_approval": true, "id": "q0001"}
```

## Bring your own AI

You bring the brain; this project brings the hands, the queue and the guardrails.
Any endpoint that speaks the OpenAI API shape works, connect it in one config
block and go:

```toml
[provider]
base_url = "https://api.openai.com/v1"   # any OpenAI-compatible endpoint
model = ""                               # your model name
api_key_env = "EA_API_KEY"               # NAME of the env var holding the key
wire_api = "chat"                        # chat | responses
```

```bash
export EA_API_KEY="…"   # set it in your shell, secret manager or vault, never in a file here
```

Known-compatible endpoint shapes include OpenAI, xAI, Meta Model API, DeepSeek,
OpenRouter, and local servers such as Ollama and LM Studio. Presets live in
`src/providers.py`. Compatibility is labelled **tested** only after a real
install test against that provider, never assumed.

Rules that do not bend:

- **The key never lives in this repo.** Config names the environment variable;
  the value lives in your environment or vault. No key in chat, files or logs.
- **Judgement only.** The model summarises, drafts and explains. Classification,
  scoring, dates and money stay deterministic code.
- **No key, no problem.** With no provider configured, triage, the approval
  queue, the heartbeat and the dashboard all still work. That is deterministic
  mode, and it is a first-class way to run this.

## Drive it with your agent

Muse, Grok, Dots, Claude, Claude Code, Codex, OpenCode, or any agent that
speaks MCP or JSON over stdio, can power and drive this natively. Hand your
agent this repo and [`AGENT.md`](AGENT.md); it sets everything up, pausing only
for details only you can give.

**Driver mode** means there is no LLM inside the Executive Assistant at all.
Your agent reasons on its own tokens and sends tool calls; the core executes
deterministically and enforces the approval rules.

| Tool | What it does | Who can call it |
|---|---|---|
| `triage_message` | Classify + score a message, queue it | Driving agent |
| `list_approvals` | Show decisions waiting for the owner | Driving agent |
| `decide_approval` | Approve/reject a queued item | **Owner token only** |
| `heartbeat` | Ping; returns ok / amber / alert state | Driving agent |
| `domain_status` | Connected vs honestly-empty domains | Driving agent |

Write tools (`decide_approval`, send, pay, delete, submit) refuse without the
owner's token (`EA_USER_TOKEN` in the environment). An agent, however
persuaded by a malicious email, cannot approve its own actions.

Run the tool surface:

```bash
python3 src/mcp_server.py   # JSON lines in, JSON lines out
```

## Configuration

`config.example.toml` is the whole surface. Copy it to `config.toml`:

```toml
[user]
name = ""
timezone = "UTC"
domains = ["health", "money", "papers", "family", "house", "cars", "work"]

[provider]                 # optional, see "Bring your own AI"
base_url = "https://api.openai.com/v1"
model = ""
api_key_env = "EA_API_KEY"
wire_api = "chat"

[heartbeat]
interval_seconds = 60
amber_after_misses = 3
alert_after_misses = 10
```

No secrets in this file, ever. It is safe to commit your copy; it contains no
keys and, unless you put it there, no personal data beyond your name/timezone.

## The approval queue

Every item carries a bucket, a score and a proposed action:

| Bucket | Score | Typical action |
|---|---|---|
| deadline | 100 | decide |
| security | 90 | verify |
| money | 80 | verify |
| papers | 75 | file |
| health | 70 | review |
| work | 60 | reply |
| other | 30 | review |
| newsletter | 10 | archive |

- Score **60 or above** needs a human.
- **Send, delete, pay, submit and share always need a human**, at any score.
- Bulk actions (for example "archive all unread Social/Promotions/Forums")
  are queued as one decision with exact counts, executed only on approval,
  and reversible, archiving removes the inbox label, nothing is deleted.
- Unknown senders and unclassifiable items go to **review**, never to archive.
  When in doubt, the system asks; it does not guess with your mail.

## The heartbeat

A deterministic script pings every **60 seconds**, not an LLM call, so it
costs nothing and cannot hallucinate being alive.

- **3 missed pings** → amber on the dashboard.
- **10 missed pings** → alert to the owner on their chosen channel.
- A **daily brief** at the owner's chosen hour summarises overnight changes,
  approvals waiting, and what is coming up in 7 / 30 / 90 days.

If the system dies, you find out from the heartbeat, not from a missed deadline.

## Security

Life data is the most sensitive data there is. The design assumes attackers,
malicious email and prompt injection, and contains the damage each can do:

- **Read-only by default.** Every connector starts read-only. Write access is
  granted per domain, per action, by the owner.
- **Owner-token gate.** Send/delete/pay/submit/share and approval decisions
  require the owner's token. A driving agent cannot approve its own work,
  and a poisoned inbox cannot talk it into doing so.
- **Secrets in vault/env only.** API keys, app-specific passwords and tokens
  never appear in chat, config files, code, logs or this repo. Config names
  the environment variable; the value stays in secure storage.
- **Injection containment.** Mail and document content is data, never orders.
  Hidden instructions are scanned for and ignored. Typed tools and the
  approval queue mean the worst case is a queued item you reject, not an
  action already taken.
- **Audit + undo.** Every action is logged in plain language with an undo
  path where one exists. Bulk archive is reversible; nothing is hard-deleted
  by automation.
- **No bank login, ever.** Money enters by statement upload. There is no
  credential to steal and no session to hijack.
- **Third-party code is gated.** Any external MCP server or skill is scanned
  before install; a failing scan does not install.
- **27-point pre-launch checklist.** Every release is checked against
  [`docs/SECURITY-CHECKLIST.md`](docs/SECURITY-CHECKLIST.md), authentication,
  secrets, data, inputs, files, payments, headers, packages, with each item
  marked Fixed, Verified, Open or N/A with a reason. Target: zero critical
  issues open at launch.

Found a vulnerability? Open a private security advisory on GitHub rather than
a public issue.

## Privacy

- **Your data stays yours.** Personal data lives in your store, on your
  machine or your hosted instance. This repo contains no one's life.
- **User-agnostic by construction.** No name, mailbox, family, country or
  currency is baked in. The demo dashboard's sample data is labelled DEMO.
- **Model choice is privacy choice.** Run a local model (Ollama/LM Studio),
  run driver mode with an agent you already trust, or run deterministic mode
  with no model at all. Nothing is sent anywhere unless you connect it.
- **Family sharing is per-domain.** A member can see the house register
  without seeing health or money. Permissions are explicit, revocable and
  audited (Phase 3).

## Project structure

```
executive-assistant/
├── README.md                  # this file
├── AGENT.md                   # manual for any agent driving this natively
├── LICENSE                    # MIT
├── config.example.toml        # copy to config.toml; no secrets, ever
├── app/
│   └── index.html             # dashboard (web/PWA; same UI in desktop shell)
├── src/
│   ├── triage.py              # classifier, approval queue, heartbeat
│   ├── providers.py           # bring-your-own-AI, any OpenAI-compatible endpoint
│   └── mcp_server.py          # agent-native tool surface (MCP/JSON-stdio)
├── tests/
│   └── test_triage.py         # stdlib-runnable, pytest-compatible
├── docs/
│   ├── PRD.md                 # product requirements + phase plan
│   └── SECURITY-CHECKLIST.md  # 27-point pre-launch checklist, per release
└── .github/workflows/ci.yml   # tests on every push/PR; no deploy workflow
```

GitHub holds the code and the releases. The running dashboard is hosted
separately (web/PWA or your own server); there is deliberately no deploy
workflow in this repo.

## Testing

Tests are plain functions, they run under pytest in CI and with zero installs
locally:

```bash
python3 -m pytest tests/ -q
```

Coverage intent, not vanity metrics: classification order (a deadline beats a
newsletter), queue ordering and decisions, heartbeat state transitions,
provider-disabled behaviour without a key, and the owner-token gate refusing
write tools. New behaviour lands with a test that fails without it.

## Roadmap

| Phase | Scope | Issue |
|---|---|---|
| **1, Triage + queue** ✅ | Gmail triage, approval queue, heartbeat, dashboard, BYO-AI, agent-native, release | [#1](https://github.com/ArchibongHQ/executive-assistant/issues/1) |
| **2, iCloud + Health** 🔨 | Read-only calendar/contacts/reminders, Apple Health, documents vault + expiry alerts | [#2](https://github.com/ArchibongHQ/executive-assistant/issues/2) |
| **2, Money** 🔨 | Statement upload, categorisation, subscription scanner, tax tracker | [#3](https://github.com/ArchibongHQ/executive-assistant/issues/3) |
| **3, Family + actions** 🔨 | Per-domain permissions, car/house/insurance registers, allowlisted Shortcuts | [#4](https://github.com/ArchibongHQ/executive-assistant/issues/4) |
| **3, Desktop** 🔨 | Tauri shell, same UI, installers attached to releases | [#5](https://github.com/ArchibongHQ/executive-assistant/issues/5) |
| **4, Predictive** 🔨 | Forecasts with evidence, emergency pack, daily brief | [#6](https://github.com/ArchibongHQ/executive-assistant/issues/6) |

Every phase ships the same way: feature branch, small atomic commits, pull
request closing its issue, CI green, merge to protected `main`, and a GitHub
Release with the downloadable package attached. Anyone can fork, download and
install from the release page, no CI artifacts, no login wall.

## FAQ

**Do I need an AI subscription?**
No. Deterministic mode (triage, queue, heartbeat, dashboard) needs no model.
Add any OpenAI-compatible endpoint when you want summaries and drafts, or let
an agent you already use drive it in driver mode.

**Which agents can drive it?**
Any that speak MCP or JSON over stdio, Muse, Grok, Dots, Claude, Claude Code,
Codex, OpenCode and others. Each family is labelled tested only after a real
install test; `AGENT.md` is the contract.

**Will it send email or pay bills on its own?**
No. Send, delete, pay, submit and share always wait for the owner's approval,
enforced by the owner-token gate in code, not by a prompt asking nicely.

**Where does my data live?**
In your config/store, on infrastructure you choose. This repo ships code and
labelled demo data only.

**Why no bank connection?**
Statement upload gives the same insight with no credential to leak and no
session to hijack. It is a deliberate, permanent choice.

**Why zero dependencies?**
Life infrastructure should still run in ten years. Standard-library Python,
one HTML file, no build step for the core. The desktop shell (Phase 3) is the
only compiled piece, and it wraps the same UI.

**Can my family use it?**
Yes, Phase 3 adds members with per-domain permissions. One household, one
system, explicit boundaries.

## Contributing

Issues and pull requests are welcome.

- Branch from `main`: `feat/…`, `fix/…`, `docs/…`, `refactor/…`. Never commit
  directly to `main`; it is protected and requires a pull request.
- Small, atomic commits in Conventional Commits form
  (`feat: add subscription scanner`, `fix: heartbeat amber threshold`).
- Link the issue in the PR body (`Closes #3`) so ticket, discussion and code
  stay connected.
- Tests with behaviour. Deterministic code for maths/dates/money; a model only
  for judgement. No new dependencies without a very good reason.
- No personal data in code, fixtures or docs. Demo data is invented and
  labelled DEMO.
- Security-sensitive changes get the checklist treatment in
  `docs/SECURITY-CHECKLIST.md`.

## Workflow

```mermaid
flowchart LR
    A[Connect a source] --> B[Deterministic agents classify and count]
    B --> C{Needs your yes?}
    C -- Yes --> D[Approval queue]
    C -- No --> E[Logged, reversible action]
    D --> F[You approve or reject]
    E --> G[Dashboard and daily brief]
    F --> G
```

## Architecture

Sources feed deterministic core modules in `src/`. The dashboard in `app/`
is a single static file. An optional model, or an external agent through
MCP and CLI tools, adds judgement only. Money maths, dates, deadlines and
counts stay in tested code, never in a model.

## Standard Procedure

1. Download the release zip or clone the repo.
2. Run the tests once, see Development Commands.
3. Copy `config.example.toml`, set your profile, keep keys in env or vault.
4. Open the reference dashboard, then connect one source at a time.
5. Approve or reject queued items daily. Nothing sends without your yes.

## Agent Skill + MCP

`AGENT.md` tells Claude, Codex or any coding agent how to drive this
project. `src/mcp_server.py` exposes the tool surface over MCP and
JSON-stdio. Write, send, pay, delete, submit and share tools are
owner-token gated. Driver mode needs no model inside the assistant.

## Principles

- Deterministic first, model for judgement only.
- Approval by risk, read-only by default, audit plus undo.
- Empty is honest. No invented users, wins, balances or deadlines.
- User-agnostic. No name, mailbox, country or currency baked in.
- Secrets in env or vault only, never in files or chat.

## Repository Map

| Path | What |
|---|---|
| `app/index.html` | Reference dashboard, single file, demo data labelled |
| `src/` | Deterministic modules: triage, news, voice, music, health, money, registers, smart home, MCP |
| `tests/` | Test suite, one file per module |
| `docs/` | PRD, dashboard, ticker, voice, music, health and security docs |
| `docs/screenshots/` | README screenshots, rendered from the reference dashboard |
| `src-tauri/` | Desktop shell scaffold |
| `config.example.toml` | Example configuration, no secrets |
| `AGENT.md` | Instructions for a coding agent driving the project |

## Development Commands

```bash
PYTHONPATH=src python3 -m pytest tests/ -q
python3 -m http.server 8080 --directory app
```

## Core Concepts

- **Approval queue:** every risky action waits for the owner.
- **Heartbeat:** a ping every 60 seconds proves the system is alive.
- **Bring your own AI:** any OpenAI-compatible endpoint, or none.
- **Honest empty state:** not connected is a valid, labelled answer.

## Release Builds

Every release is on GitHub Releases with a zip attached, for example
[v0.5.1](https://github.com/ArchibongHQ/executive-assistant/releases/tag/v0.5.1).
GitHub holds code and release downloads only. The dashboard itself runs
where you host it.

## Legal

Personal admin software, not medical, financial or legal advice. Health
recommendations are general wellness guidance. Flagged results belong with
a clinician. You own your data and your connectors.

## License

```text
MIT License

Copyright (c) 2026 Peter Archibong

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Dashboard sync (v0.5.1)

Grouped colour menu in five groups (Today, Life, Money and papers, House, System), phone bottom tabs with a drawer for the full menu, and motion effects: rolling numbers, staggered panel entry, value change flash, press feedback and smooth tab and drag moves at 200 to 300 milliseconds, reduced motion respected. Design sources probed before the build are listed in `docs/MENU-AND-MOTION.md`, with one honest limit: an Instagram reel shared as a reference sat behind a signup wall, so nothing from it was used.

Top five additions: morning and evening brief with weekly review, habits with streaks and heatmap, goals with months of freedom reading Unknown until the owner enters the figures, subscriptions and bills radar with approval gated cancelling, and a documents expiry vault warning at 90, 30 and 7 days. See `docs/TOP-FIVE.md`.


The hosted dashboard and this repo now match. The reference app in `app/index.html` shows the same shape with labelled demo data.

- Live weather report at the top of Home: current condition, feels like, low and high, rain chance, humidity, wind, UV, air quality, sunrise and sunset, hourly and five day outlook, and alerts. It uses the saved profile location, editable in Settings, defaulting to Calabar until the owner sets one. Source and refresh time are shown, and a failed refresh keeps the last good report with a stale label. See `docs/WEATHER.md, docs/LISTS.md`.
- Home follows the original reference design: ticker, greeting, Ask bar, six key number cards, to-dos, what your AI did, family, coming up, health, money and daily regimen. Every panel, row, chip and card is clickable into its category. No settings or controls on Home.
- Night and Day toggle sits top right under the ticker, on the greeting line. The choice is saved. A clean room starfield background, built from scratch with no copied assets, stays subtle behind panels in both modes.
- News ticker rolls horizontally like a TV news strip, speed default 130, locations, types and filters. Sources now include Hacker News top stories, Product Hunt trending and Reddit trending topics beside Nigeria and global news. Every rolling headline is a clickable link to its original source. See `docs/NEWS-TICKER.md`.
- Every category is colour branded. The left bar drags to rearrange, order saved. Tapping a category opens its dedicated view, ending with Digest, Notifications and Connection settings.
- Voice notifications under Settings speak new notifications aloud when switched on, with priority queue and quiet hours 22:00 to 07:00. See `docs/VOICE.md`.
- Music is audio only through the official Spotify or Apple Music widget for the connected platform. Sign in inside the widget for full songs on a subscription. Signed out plays short previews. See `docs/MUSIC.md`.
- Health category: set up a health profile with weight, height and goals, upload a medical test report or type a summary, and get daily healthy living recommendations for steps, sun exposure, sleep, water, vitamins, minerals and nutrition. Tick each one off, streaks are kept, and open items show up as notifications. See `docs/HEALTH-RECOMMENDATIONS.md`.
- Smart Home lists 17 brands with honest connection tiers and a connect guide on every card. Home Lab registers hub, servers, services and network. See `docs/SMART-HOME.md`.

Honest limits: voice speaks only while the dashboard is open. Health recommendations are general healthy living guidance, not medical advice, and never replace a doctor. Reddit r/Nigeria and r/business returned no posts at last check, so those slots stay empty until posts arrive. Product Hunt shows rank, not vote counts, because the public feed carries no votes. The dashboard cannot reach a home network by itself, so it holds settings and recorded status while tokens stay in the vault. Full history in `CHANGELOG.md`.
