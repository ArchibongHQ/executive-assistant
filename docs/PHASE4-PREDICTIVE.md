# Phase 4 — Predictive alerts, emergency mode, daily brief (Issue #6)

Deterministic first, like the rest of the core. No model, no new
dependencies, no invented data. A forecast that cannot show its evidence
does not ship.

## src/predictive.py
- `forecast_deadlines(events)` — next occurrence per recurring item from
  the median interval of recorded dates. Needs 2+ occurrences.
- `cashflow_projection(monthly, months_ahead, starting_balance)` —
  least-squares trend on monthly net (income − expenses) from statement
  summaries. Needs 3+ months. Currency is whatever the user records;
  none is assumed.
- `health_trend_flags(series)` — recent-half vs earlier-half averages,
  flags moves past a threshold. A prompt to look, never a diagnosis.
  Needs 4+ points per metric.
- `OpportunityScanner` protocol + `RenewalScanner` — plug-in scanners read
  only the user's own records (renewals/subscriptions in a window) and
  return evidence-carrying opportunities. No scanner may invent a price,
  quote or saving.
- Every `Prediction` carries `evidence`, `confidence` (0–1, from evidence
  quantity/consistency) and the label "Not advice — a forecast from your
  own recorded data." Thin data returns `insufficient_data` naming what
  is needed, instead of a guess.

## src/emergency.py
One-tap emergency pack: contacts, documents index, medical summary fields
(blood type, allergies, conditions, medications, doctor, insurance — all
owner-supplied). `summary_view()` is dashboard-safe (counts + gaps only).
`export_bundle()` is owner-token gated (`EA_OWNER_TOKEN`, constant-time
compare; share is a high-risk action) and returns a manifest with a
SHA-256 of its canonical JSON plus a share warning. Missing sections are
named as missing.

## src/brief.py
`compose_brief()` builds the 06:00 brief: heartbeat status, overnight
changes, approvals waiting, coming up in 7/30/90 days, optional
forecasts. Plain text + escaped HTML. Empty sections say so plainly.

## Wiring (coordinator)
- Feed `forecast_deadlines` from the documents/renewals register,
  `cashflow_projection` from Phase 2 statement summaries,
  `health_trend_flags` from Health sync series.
- Expose MCP tools `predictions`, `emergency_summary` (read) and
  `emergency_export` (owner-token gated, like `decide_approval`).
- Schedule `compose_brief` at the user's chosen hour (default 06:00
  local); delivery channel is the host agent's job, not this module's.

## Risks / limits
- Median-interval forecasts miss one-off changes (a policy cancelled, a
  price changed). Evidence lines let the user judge; approvals still gate
  any action taken on a forecast.
- Cash-flow trend is linear; seasonal income will bend it. Confidence
  drops with noisy months, and the label says not advice.
- Health flags are arithmetic on recorded points, not medicine.
- Emergency export is only as complete as what the owner recorded;
  completeness gaps are printed in every manifest.
