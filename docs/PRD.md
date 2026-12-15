# Executive Assistant, Personal Life Operating System
## Implementation Plan / PRD v0.1, 14 Dec 2026 (WAT)
Owner: Peter Archibong (ArchibongHQ)

## 1. Decision: what this will be

**Recommendation: agentic workflow first, web dashboard as its face, desktop wrapper later.**

| Option | Verdict | Why |
|---|---|---|
| Web app only | No | A pretty board with no agent behind it goes stale in a day. |
| Desktop app only | Not yet | Locks you to one machine; phone is where life happens. |
| Desktop app + web UI | Phase 3 | Good for local files, cars, house, offline docs. Tauri shell around the same web UI. |
| **Agentic workflow + web dashboard (PWA)** | **Build this** | The agent already runs 24/7, has Gmail, calendar, goals, crons, WhatsApp/Telegram. Dashboard is the control room; agents do the work; phone installs it as a PWA. |
| Native iPhone app | Phase 4, only if needed | Needed only for HealthKit background sync, App Intents, widgets. Start with PWA + Shortcuts. |

Plain version: the dashboard does not automate your life. The agents behind it do.
The dashboard shows what they did, what needs your yes, and what is coming.

## 2. Reference UI, copy, then improve

Copied from your screenshot: left icon rail with badges, greeting + overnight
summary, Ask-anything command bar, 6 metric cards, Today's to-dos, What your AI
did, Family, Coming up 90 days, Health flags, Money, Daily regimen.

Improvements over the screenshot:
1. **Approval queue first.** Screenshot buries decisions in to-dos. Ours ranks
   "needs your yes" above everything, with Approve / Edit / Reject and a why line.
2. **Honest empty states.** Screenshot invents John, Leo, labs, $18,420 income.
   Ours never invents: not-connected domains say so, with the one tap that connects them.
3. **Connector status strip.** Every domain shows Connected / Needs you / Not connected,
   last sync time, and source. No silent stale data.
4. **Heartbeat.** Per-minute ping (see §7), visible pulse, last-ping clock, missed-ping alert.
5. **Operate-mode motion.** Rolling numbers, 40ms list stagger, button press scale 0.96,
   200 to 300ms ease-out, value-change flash. No scroll-linked animation inside the
   dashboard (your standing rule); Smooth-Scroll Operator is for landing pages, not ops screens.
6. **Dark mode, density toggle, keyboard-first** (⌘K command bar), 44px+ touch targets,
   WCAG AA contrast, reduced-motion respected (gentler, not frozen).
7. **Audit + undo.** Every AI action logs what, why, source, confidence, and undo where possible.
8. **Risk panel.** Expiring papers, insurance gaps, security, deadlines, one place.

Design research basis: MotionSites app/dashboard prompts (animated previews,
one-screen dashboards) [motionsites.co]; Behance "AI-Powered Life Management
SaaS Dashboard" (light mode, multi-tier nav, life pillars) [behance.net/gallery/256342845];
Dribbble for micro-interactions, Mobbin for real shipped flows, Awwwards for
motion, with the warning that dashboard shots invent numbers and skip empty/error
states, which this PRD explicitly designs for. Your design knowledge base
(13 Dec 2026) governs: mode first (Operate), motion budget, border rules,
accent ≤5 to 10%, one hero element per view.

Skills deployed for v0 prototype: frontend-design, impeccable principles,
baseline-ui, apple-design, mobile-native, animate / choreograph /
animation-performance, fixing-accessibility, fixing-motion-performance,
fix-layout-shift, emil-design-eng, unslop/humanizer for copy, ponytail
(smallest thing that works). Not applicable: GSAP/Three.js/Remotion (no
scroll spectacle in Operate mode), Smooth-Scroll Operator (banned in dashboards),
design-taste (uninstalled, gate suspended), hyperframes (security-blocked).

## 3. Domains (full coverage)

Health & labs · Routine & habits · Family & kids · Money, tax, investments ·
Documents & forms · Papers (passport, permits, IDs) · Cars · House & utilities ·
Insurance · Legal · Work & career · Travel · Shopping & inventory ·
Subscriptions · Digital life & security · Learning · Social & community ·
Pets · Emergency readiness · Goals & projects.

Each domain gets: owner agent, data sources, read/write level, approval level,
freshness SLA, empty-state connect action. No domain ships with fake data.

## 4. Verified current state (checked 14 Dec 2026, 11:31 WAT)

- **Gmail: connected**, [owner mailbox]. Inbox,
  thousands of unread threads. Primary [owner mailbox]
  is **not** the connected mailbox, add it or switch default. This is the
  single biggest EA win available today: triage, invoices, papers, renewals
  all hide in that unread pile.
- **Apple Health: connector exists, 0 records synced** (daily-metrics, sleep,
  workout all empty). Needs iPhone permission + sync before any health panel is real.
- **Already running:** goals/tracking, crons, WhatsApp, Telegram bot,
  Google Docs/Sheets/Drive, GitHub, Dropbox, Spotify, Canva.
- **Not connected:** bank/money, calendar write path to confirm, iCloud
  (Calendar/Contacts/Reminders/Notes/Drive), car, house/smart home, insurance.

## 5. iPhone / MCP research, verified, not pasted

Verified live 14 Dec 2026:
- **epinethrone/icloud-mcp** (GitHub, MIT, self-hosted): Mail, Calendar,
  Contacts, Reminders, Notes, iCloud Drive, Maps, Messages, Health, Photos;
  126 to 134 tools; app-specific password; Mac helper for Reminders/Notes/Drive/
  Messages/Photos/Health; Health via iPhone Shortcut writing to iCloud Drive;
  approval-first, prompt-injection safety. Strongest candidate, **but** it
  needs SkillSpector gate + your approval before install, and a Mac or
  self-hosted server for the helper half. Without a Mac, Mail/Calendar/Contacts
  still work over standard protocols.
- **JonathanRReed/Apple-MCPs** (GitHub): macOS-native Mail/Calendar/Reminders/
  Messages/Contacts/Notes/Shortcuts/Files; SMS/RCS via paired iPhone.
  Only useful if a Mac is always on.
- **shortcut-forge** (PyPI): builds signed .shortcut files from a description;
  Mac signs, iPhone taps to add. Good for creating automations, not for live data.
- **Apple native path:** App Intents is Siri/Shortcuts surface; MCP is the
  external-agent surface. Apple has **no consumer system MCP** for iPhone
  today (WWDC 2026 split; 9to5Mac beta groundwork Sep 2025). Do not plan on it.
- **Unverified from the pasted blueprint:** Askew MCP, AxisMCP, Vanta,
  Zeptap, Manina, health-export-mcp names could not be confirmed in this
  pass. Treat as leads, not facts. Full device UI control (tap/swipe agents)
  is rejected for v1: fragile, high privacy risk, Developer Mode/hardware.

Recommended iPhone stack: (1) Muse Apple Health sync permission,
(2) icloud-mcp read-only first (Calendar/Contacts/Reminders), gated,
(3) 3 to 5 allowlisted Shortcuts (log expense, scan document, health export,
family update, car/house action), (4) PWA push for approvals only.

## 6. Architecture

```
Phone (PWA + Shortcuts + Health) ─┐
Gmail / Calendar / Drive ─────────┤
iCloud MCP (read-first) ──────────┼─> Ingestion (deterministic scripts)
Bank export / manual upload ──────┘        │  classify, extract, dedupe
                                           v
                              Life Graph DB (Postgres/Supabase or Neon)
                              people · papers · money · health · assets
                              events · tasks · approvals · audit log
                                           │
                    Domain agents (Health, Money, Family, Papers, Home…)
                    deterministic tools first, LLM for judgement only
                                           │
                    Approval queue ──> Dashboard (web/PWA) ──> you
                    Heartbeat + crons ──> WhatsApp/Telegram alerts (rare)
```

Rules: read-only by default; writes need approval by risk tier
(low = auto + log, medium = one-tap approve, high = explicit confirm,
money/legal/medical-send = always you). Secrets in Secure Vault only.
Document sandbox: hidden-instruction scan before any doc reaches a model.
Export/delete everything, one tap. Audit log is append-only.

Stack (your adopted stack, free tiers first): Next.js/React PWA, Supabase or
Neon Postgres, Clerk auth, Cloudflare hosting/R2, Resend, PostHog, Sentry,
Upstash queues. Desktop later: Tauri shell, same UI, local file/car/house access.

## 7. Heartbeat, per minute

- Dashboard client pings every **60 seconds**; pulse dot + "last ping HH:MM:SS WAT"
  + countdown ring. Implemented in v0 prototype now.
- Server heartbeat job every minute: check connector freshness, approval
  deadlines, missed syncs. **Deterministic script, not an LLM call** , 
  an agent waking every minute would burn tokens for nothing.
- Escalation: 3 missed pings = amber; 10 = WhatsApp alert. Overnight
  summary at 06:00 WAT; weekly review Sunday.
- Cost guard: heartbeat writes one row/minute, pruned daily. No model in the loop.

## 8. Build phases

**Phase 0 (done today):** PRD + clickable v0 prototype copying your UI,
real Gmail/health status, honest empty states, heartbeat live.
**Phase 1 (week 1):** Gmail triage agent (unread pile → categories, papers,
invoices, renewals), approval queue, calendar read, daily 06:00 brief.
Success: inbox unread <100, zero missed deadlines.
**Phase 2 (weeks 2 to 3):** iCloud read-only (gated install), Health sync,
documents vault with expiry tracking, money via statement upload (no bank login).
**Phase 3 (month 2):** Shortcuts actions, family sharing with permissions,
car/house/insurance registers, tax year-round tracker, Tauri desktop shell.
**Phase 4:** predictive alerts, opportunity scanner (subscriptions, renewals,
better quotes), simulation, emergency mode. Native iPhone only if PWA limits bite.

Every phase: branch + PR + atomic commits, 27-point security checklist before
"done", Release with installers for desktop builds, no invented data ever.

## 9. Decisions needed from Peter

1. Add [owner mailbox] as second mailbox, or keep pe.archibong only?
2. iPhone Health permission tap (link sent when you say go).
3. Approve SkillSpector gate run on icloud-mcp (install only on ALLOW / your WARN approval).
4. Is there an always-on Mac? (Decides Apple-MCPs vs protocol-only iCloud.)
5. Money source: statement uploads (safe, recommended) vs bank connector?
6. Family members to include, and who sees what?
