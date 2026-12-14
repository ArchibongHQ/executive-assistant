# Phase 3 — Shortcuts actions, family sharing, registers (Issue #4)

Deterministic, stdlib-only, user-agnostic. No member, car, house or policy
is baked in; everything is created by the owner at runtime and stored in
the user's own Life Graph DB. This slice decides and records — it never
executes a phone action, sends a message, or shares anything by itself.

## Family sharing — `src/family.py`
- Roles: `owner` (exactly one, cannot be demoted or revoked), `admin`,
  `member`, `viewer`.
- Per-domain permission matrix over the README domains, levels
  `none < read < write < admin`. Defaults hide sensitive domains
  (health, money, tax, papers, security, legal) from member/viewer and
  cap admin at read there; the owner grants more per member, per domain.
- Invite flow: `invited → accepted | declined | revoked | expired`
  (7-day default expiry). Only the invitee can accept/decline; only
  owner/admin invite or revoke; only the owner changes roles.
- Pending/declined/revoked/expired members have `none` everywhere.
- Append-only audit log: owner added, invites, transitions, role and
  permission changes, each with actor and timestamp.
- Sharing changes are high-risk: at the tool layer they must pass the
  approval queue (`share` is always-approve) and the owner token, exactly
  like `decide_approval` in `src/mcp_server.py`.

## Registers — `src/registers.py`
- `Car`: service, insurance and registration due dates.
- `HouseItem`: maintenance, warranty, utility; `interval_days > 0` makes
  it recurring and rolls the due date forward to the next occurrence.
- `Policy`: insurance renewal by kind (car/home/health/life/travel/general).
- `Registers.coming_up(today, horizon_days=90, member_id=None)` merges all
  three into one soonest-first alert list; overdue always included,
  unknown dates skipped (never invented), urgency 100/90/75/50 aligned
  with triage scores. `member_id` filters to that member's items plus
  unassigned ones — pair it with `Household.can()` before showing a domain.

## Shortcuts — `src/shortcuts.py`
- Allowlist only. Unknown shortcut name = `refused`, always.
- Each entry: name, description, risk tier (`low|medium|high`),
  `approval_required`. High risk forces approval on — it cannot be
  configured away.
- `request(name, args, approved=False)` returns a decision
  (`refused | needs_approval | cleared`) for the phone bridge; it never
  executes anything. `approved=True` means a human already said yes in
  the approval queue.
- Seed allowlist from the README phone plan: `log_expense`,
  `scan_document` (low, cleared), `health_export`, `family_update`
  (medium, approval), `car_action`, `house_action` (high, approval).
- Only owner/admin extend or shrink the allowlist; every register, remove
  and request is audit-logged.

## Wiring still to do (integration, not this slice)
- MCP tools: `family_matrix`, `invite_member`, `set_permission`,
  `coming_up`, `shortcut_request` — writes behind `EA_USER_TOKEN`,
  sharing/shortcut approvals queued as triage items.
- Persistence: members, registers, allowlist and audit in the Life Graph
  DB; invite delivery (email/Telegram) is a send action = approval first.
- Dashboard: family hub renders `Household.matrix()`; coming-up timeline
  consumes `Registers.coming_up()` for 30/90/365-day views.
- Phone bridge that actually runs a cleared shortcut (Shortcuts URL
  scheme / companion), with result callback logged to audit.

## Tests
`tests/test_family.py`, `tests/test_registers.py`, `tests/test_shortcuts.py`
— 12 tests, plain functions, run under pytest or directly.
