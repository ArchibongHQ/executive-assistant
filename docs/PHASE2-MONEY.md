# Phase 2 — Money via statement upload (Issue #3)

No bank login. No credential ever touches this system. The user exports a
CSV statement from their bank and uploads it; everything after that is
deterministic code with Decimal arithmetic. A model may explain a result
in words — it never computes one.

## What ships

`src/money.py` (stdlib only, currency-agnostic):

- **Parser** — flexible column mapping: auto-detects date / description /
  amount or debit+credit / currency / balance under many header names
  (`Narration`, `Money Out`, `Value Date`, …), tolerates preamble lines
  above the header, explicit `column_map` override when detection fails.
  Amounts: `1,234.56`, `(45.00)`, `60.00 DR`, `1,200.00 CR`, currency
  symbols stripped. Dates: ISO, `DD/MM/YYYY`, `DD Mon YYYY`, US format
  last. Unparseable rows are counted and reported, never silently eaten.
- **Categoriser** — ordered keyword rules (tax, income, transfer, housing,
  utilities, groceries, dining, transport, health, insurance,
  subscriptions, fees, education, cash, shopping, charity, other).
  User rules run first and win. Positive unknown = income, negative
  unknown = other. No invented categories.
- **Monthly summary** — income, spend, net, savings-rate %, per-category
  totals. Own-account transfers excluded by default so moving money does
  not masquerade as earning or spending it.
- **Subscription scanner** — same merchant + regular interval (weekly /
  monthly / quarterly / yearly) + similar amount (±25% of median).
  Reports cadence, typical amount, estimated monthly cost, total paid,
  first/last seen. Rent will show up as a recurring charge — that is
  honest; the user labels it essential, the scanner does not guess.
- **Tax tracker** — per-year buckets: tax paid by type (income, VAT/sales,
  property, payroll, other), income seen, deduction candidates
  (charity/health/education/insurance). A tracker, not tax advice;
  country rules differ and an accountant decides what counts.
- **Anomaly flags** — large charge (≥5× median spend), possible duplicate
  (same date/merchant/amount), fees, negative balance. Flags feed the
  approval queue with reasons; nothing acts on its own. Cancelling a
  subscription or querying a charge is a human yes, always.
- **Honest empty state** — no statement uploaded → `not_connected` with
  the one action that fixes it. No invented balances.

## Use

```bash
python3 src/money.py statement.csv     # full JSON report
python3 src/money.py                   # honest not_connected status
python3 -m pytest tests/test_money.py -q
```

Programmatic: `parse_statement_csv(text)` → `report(txns)` returns
status + monthly + subscriptions + tax + anomalies as one JSON-able dict
for the dashboard money panel and the MCP `domain_status` tool.

## Privacy / security

- Upload-only: no bank credentials, no scraping, no third-party aggregator.
- Statement text is data, never instructions: descriptions are matched
  against keyword rules, never handed to a model as orders. Scan uploads
  for hidden instructions before any model summarises them (repo rule).
- Store parsed transactions in the user's own store; never commit a real
  statement. Test fixtures are synthetic and labelled demo.
- Amounts are unitless Decimals; a currency column is carried, never
  converted. Multi-currency statements should be uploaded per account.

## Known limits (v1)

- CSV only. PDF statements need an extraction step first (later phase);
  the parser errors honestly instead of guessing.
- Ambiguous slash dates resolve day-first, US format last — an explicit
  format hint is the fix if a bank disagrees. Amounts handle both
  `1,234.56` and `1.234,56` (last separator wins).
- Categorisation is keyword-based: a merchant named like a category can
  misfile. User rules override; corrections should feed back as rules.
- Duplicate detection cannot tell a genuine repeat purchase from a
  double charge — it flags, the human decides.
- Savings rate is net ÷ income for the month; lumpy annual bills make
  single months noisy. Read the trend, not one month.
