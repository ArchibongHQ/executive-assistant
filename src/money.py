"""Money via statement upload. No bank login, ever.

Deterministic only: parsing, categorising, summing, scanning and flagging
are plain code (Decimal arithmetic). A model may explain a result in words;
it never computes one. Currency-agnostic: amounts are unitless Decimals,
an optional currency column is carried through, never converted.

Honest empty state: no transactions -> status "not_connected", zeros,
and the one action that fixes it (upload a statement CSV).
"""
from __future__ import annotations

import csv
import io
import json
import re
import statistics
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

# ---------------------------------------------------------------- columns
ALIASES = {
    "date": ("date", "transaction date", "txn date", "value date",
             "posted date", "posting date", "booking date"),
    "description": ("description", "narration", "details", "payee", "memo",
                    "transaction details", "particulars", "reference"),
    "amount": ("amount", "transaction amount", "value", "net amount"),
    "debit": ("debit", "debits", "money out", "withdrawal", "withdrawals",
              "paid out", "out"),
    "credit": ("credit", "credits", "money in", "deposit", "deposits",
               "paid in", "in"),
    "currency": ("currency", "ccy"),
    "balance": ("balance", "running balance", "closing balance"),
}
DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
                "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y",
                "%m/%d/%Y", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S")


@dataclass
class Transaction:
    date: date
    description: str
    amount: Decimal          # signed: + money in, - money out
    category: str = "other"
    currency: str = ""
    balance: Decimal | None = None

    def to_jsonable(self) -> dict:
        d = asdict(self)
        d["date"] = self.date.isoformat()
        d["amount"] = str(self.amount)
        d["balance"] = None if self.balance is None else str(self.balance)
        return d


@dataclass
class ParseResult:
    transactions: list[Transaction] = field(default_factory=list)
    skipped: int = 0
    errors: list[str] = field(default_factory=list)
    columns: dict = field(default_factory=dict)  # field -> header found


def _norm_header(h: str) -> str:
    return re.sub(r"[^a-z ]", "", h.strip().lower()).strip()


def map_columns(headers: list[str]) -> dict:
    """Flexible header mapping; explicit user mapping wins (see parse)."""
    found = {}
    norm = {_norm_header(h): h for h in headers}
    for field_name, aliases in ALIASES.items():
        for alias in aliases:
            if alias in norm:
                found[field_name] = norm[alias]
                break
    return found


def parse_amount(raw: str) -> Decimal | None:
    """'1,234.56' / '(45.00)' / '£45.00 DR' / '-45' -> signed Decimal."""
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s in {"-", "--"}:
        return None
    negative = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    if re.search(r"\bDR\b", s, re.I):
        negative = True
    s = re.sub(r"\b(DR|CR)\b", "", s, flags=re.I)
    s = re.sub(r"[^\d.,\-+]", "", s)          # drop currency symbols/spaces
    if "," in s and "." in s:                  # last separator is decimal
        if s.rfind(",") > s.rfind("."):        # 1.234,56 -> 1234.56
            s = s.replace(".", "").replace(",", ".")
        else:                                  # 1,234.56 -> 1234.56
            s = s.replace(",", "")
    elif "," in s:                             # 1234,56 or 1,234
        s = s.replace(",", ".") if re.search(r",\d{1,2}$", s) \
            else s.replace(",", "")
    if not re.search(r"\d", s):
        return None
    try:
        value = Decimal(s)
    except InvalidOperation:
        return None
    return -abs(value) if negative else value


def parse_date(raw: str) -> date | None:
    s = str(raw or "").strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_statement_csv(text: str, column_map: dict | None = None,
                        rules: list | None = None) -> ParseResult:
    """Parse statement CSV text. column_map overrides auto-detection,
    e.g. {"date": "Txn Date", "amount": "Value"}."""
    result = ParseResult()
    # Tolerate preamble lines above the header row (many banks add them):
    # the header is the first line containing a recognisable date column.
    lines = text.splitlines()
    start = 0
    for i, line in enumerate(lines[:15]):
        headers = next(csv.reader([line]), [])
        if "date" in map_columns(headers):
            start = i
            break
    reader = csv.DictReader(io.StringIO("\n".join(lines[start:])))
    if not reader.fieldnames:
        result.errors.append("no header row found")
        return result
    cols = map_columns(reader.fieldnames)
    cols.update(column_map or {})
    result.columns = cols
    if "date" not in cols or "description" not in cols:
        result.errors.append(f"missing date/description column; saw {reader.fieldnames}")
        return result
    if "amount" not in cols and not ({"debit", "credit"} & set(cols)):
        result.errors.append("missing amount (or debit/credit) column")
        return result

    for n, row in enumerate(reader, start=start + 2):
        when = parse_date(row.get(cols["date"], ""))
        desc = (row.get(cols["description"]) or "").strip()
        if "amount" in cols:
            amount = parse_amount(row.get(cols["amount"], ""))
        else:
            debit = parse_amount(row.get(cols.get("debit", ""), "")) or Decimal(0)
            credit = parse_amount(row.get(cols.get("credit", ""), "")) or Decimal(0)
            amount = abs(credit) - abs(debit)
            if debit == 0 and credit == 0:
                amount = None
        if when is None or amount is None or not desc:
            if any((v or "").strip() for v in row.values()):
                result.skipped += 1
                result.errors.append(f"line {n}: unparseable row skipped")
            continue
        txn = Transaction(
            date=when, description=desc, amount=amount,
            currency=(row.get(cols.get("currency", ""), "") or "").strip().upper(),
            balance=parse_amount(row.get(cols.get("balance", ""), "")))
        txn.category = categorise(txn, rules)
        result.transactions.append(txn)
    result.transactions.sort(key=lambda t: t.date)
    return result


# ------------------------------------------------------------- categories
# Ordered: first match wins. User rules (list of (category, regex)) go first.
CATEGORY_RULES = [
    ("tax", r"\b(tax|hmrc|irs|vat|paye|revenue service|customs)\b"),
    ("income", r"\b(salary|payroll|wages|pension|dividend|interest earned|refund)\b"),
    ("transfer", r"\b(transfer|own account|between accounts|savings move)\b"),
    ("housing", r"\b(rent|mortgage|landlord|service charge|ground rent)\b"),
    ("utilities", r"\b(electric|water bill|gas bill|broadband|internet|mobile|phone bill|utility|utilities)\b"),
    ("groceries", r"\b(supermarket|grocery|groceries|market|food store)\b"),
    ("dining", r"\b(restaurant|cafe|coffee|takeaway|delivery food|bakery)\b"),
    ("transport", r"\b(fuel|petrol|diesel|taxi|uber|bolt|train|bus fare|parking|toll|airline|flight)\b"),
    ("health", r"\b(pharmacy|clinic|hospital|doctor|dentist|optician|gym|health)\b"),
    ("insurance", r"\b(insurance|premium|policy)\b"),
    ("subscriptions", r"\b(subscription|netflix|spotify|icloud|apple\.com|google storage|youtube|prime|hulu|disney|adobe|microsoft 365)\b"),
    ("fees", r"\b(bank fee|service fee|charge|commission|interest charged|overdraft|late fee)\b"),
    ("education", r"\b(school|tuition|course|university|college|exam fee|books)\b"),
    ("cash", r"\b(atm|cash withdrawal|cash deposit)\b"),
    ("shopping", r"\b(amazon|store|shop|mall|retail|order)\b"),
    ("charity", r"\b(charity|donation|donate|foundation|ngo)\b"),
]


def categorise(txn: Transaction, rules: list | None = None) -> str:
    text = txn.description.lower()
    for category, pattern in (rules or []) + CATEGORY_RULES:
        if re.search(pattern, text):
            return category
    return "income" if txn.amount > 0 else "other"


# ---------------------------------------------------------------- summary
def monthly_summary(txns: list[Transaction],
                    include_transfers: bool = False) -> list[dict]:
    """Per-month income / spend / net / savings rate / category totals.
    Transfers between own accounts are excluded by default so moving
    money does not masquerade as earning or spending it."""
    months: dict[str, dict] = {}
    for t in txns:
        key = t.date.strftime("%Y-%m")
        m = months.setdefault(key, {"month": key, "income": Decimal(0),
                                    "spend": Decimal(0), "count": 0,
                                    "by_category": defaultdict(Decimal)})
        m["count"] += 1
        m["by_category"][t.category] += t.amount
        if t.category == "transfer" and not include_transfers:
            continue
        if t.amount > 0:
            m["income"] += t.amount
        else:
            m["spend"] += -t.amount
    out = []
    for key in sorted(months):
        m = months[key]
        net = m["income"] - m["spend"]
        rate = (net / m["income"] * 100) if m["income"] else None
        out.append({
            "month": key, "income": str(m["income"]), "spend": str(m["spend"]),
            "net": str(net), "savings_rate_pct":
                None if rate is None else str(rate.quantize(Decimal("0.1"))),
            "transactions": m["count"],
            "by_category": {k: str(v) for k, v in sorted(m["by_category"].items())},
        })
    return out


# ----------------------------------------------------------- subscriptions
def _merchant_key(description: str) -> str:
    s = re.sub(r"[^a-z ]", " ", description.lower())
    return re.sub(r"\s+", " ", s).strip()


CADENCES = ((6, 8, "weekly", Decimal("4.33")), (25, 35, "monthly", Decimal(1)),
            (80, 100, "quarterly", Decimal("0.33")),
            (350, 380, "yearly", Decimal("0.083")))


def scan_subscriptions(txns: list[Transaction], min_count: int = 2,
                       amount_tolerance: Decimal = Decimal("0.25")) -> list[dict]:
    """Recurring charges: same merchant, regular interval, similar amount.
    Deterministic; every hit shows its evidence (dates, amounts)."""
    groups: dict[str, list[Transaction]] = defaultdict(list)
    for t in txns:
        if t.amount < 0:
            groups[_merchant_key(t.description)].append(t)
    found = []
    for merchant, items in groups.items():
        if len(items) < min_count or not merchant:
            continue
        items.sort(key=lambda t: t.date)
        gaps = [(b.date - a.date).days for a, b in zip(items, items[1:])]
        amounts = [-t.amount for t in items]
        median_amt = statistics.median(amounts)
        if median_amt == 0:
            continue
        if max(abs(a - median_amt) / median_amt for a in amounts) > amount_tolerance:
            continue
        cadence = next(((name, factor) for lo, hi, name, factor in CADENCES
                        if all(lo <= g <= hi for g in gaps)), None)
        if cadence is None:
            continue
        name, factor = cadence
        found.append({
            "merchant": merchant, "cadence": name, "count": len(items),
            "typical_amount": str(median_amt),
            "estimated_monthly_cost": str((median_amt * factor).quantize(Decimal("0.01"))),
            "total_paid": str(sum(amounts)),
            "first_seen": items[0].date.isoformat(),
            "last_seen": items[-1].date.isoformat(),
            "category": items[-1].category,
        })
    return sorted(found, key=lambda s: -Decimal(s["estimated_monthly_cost"]))


# -------------------------------------------------------------------- tax
TAX_BUCKETS = [
    ("income_tax", r"\b(income tax|paye|self assessment|hmrc|irs)\b"),
    ("vat_sales_tax", r"\b(vat|sales tax|gst)\b"),
    ("property_tax", r"\b(property tax|council tax|land use)\b"),
    ("payroll_tax", r"\b(payroll tax|national insurance|social security)\b"),
    ("other_tax", r"\b(tax|revenue service|customs|levy)\b"),
]
DEDUCTION_CANDIDATES = ("charity", "health", "education", "insurance")


def tax_tracker(txns: list[Transaction]) -> dict:
    """Year buckets: tax paid by type, income seen, possible deductions.
    A tracker, not tax advice; rules differ by country and the user's
    accountant (or tax authority guidance) decides what counts."""
    years: dict[str, dict] = {}
    for t in txns:
        y = years.setdefault(str(t.date.year), {
            "tax_paid": defaultdict(Decimal), "income_seen": Decimal(0),
            "deduction_candidates": defaultdict(Decimal)})
        text = t.description.lower()
        if t.amount < 0:
            for bucket, pattern in TAX_BUCKETS:
                if re.search(pattern, text):
                    y["tax_paid"][bucket] += -t.amount
                    break
            if t.category in DEDUCTION_CANDIDATES:
                y["deduction_candidates"][t.category] += -t.amount
        elif t.category == "income":
            y["income_seen"] += t.amount
    return {year: {
        "tax_paid": {k: str(v) for k, v in sorted(d["tax_paid"].items())},
        "tax_paid_total": str(sum(d["tax_paid"].values(), Decimal(0))),
        "income_seen": str(d["income_seen"]),
        "deduction_candidates":
            {k: str(v) for k, v in sorted(d["deduction_candidates"].items())},
    } for year, d in sorted(years.items())}


# --------------------------------------------------------------- anomalies
def flag_anomalies(txns: list[Transaction],
                   large_multiplier: Decimal = Decimal(5)) -> list[dict]:
    """Flags for the approval queue, each with its reason. Never acts."""
    flags = []
    spends = [-t.amount for t in txns if t.amount < 0 and t.category != "transfer"]
    median_spend = statistics.median(spends) if spends else Decimal(0)
    seen: dict[tuple, int] = defaultdict(int)
    for t in txns:
        seen[(t.date, _merchant_key(t.description), t.amount)] += 1
    for t in txns:
        base = {"date": t.date.isoformat(), "description": t.description,
                "amount": str(t.amount)}
        if (t.amount < 0 and median_spend > 0
                and -t.amount >= median_spend * large_multiplier):
            flags.append({**base, "flag": "large_charge",
                          "reason": f"{-t.amount} is >= {large_multiplier}x "
                                    f"median spend {median_spend}"})
        if seen[(t.date, _merchant_key(t.description), t.amount)] > 1:
            flags.append({**base, "flag": "possible_duplicate",
                          "reason": "same date, merchant and amount seen twice"})
        if t.category == "fees" and t.amount < 0:
            flags.append({**base, "flag": "fee",
                          "reason": "bank/service fee worth reviewing"})
        if t.balance is not None and t.balance < 0:
            flags.append({**base, "flag": "negative_balance",
                          "reason": f"balance went to {t.balance}"})
    return flags


# ------------------------------------------------------------------- status
def domain_status(txns: list[Transaction]) -> dict:
    if not txns:
        return {"domain": "money", "status": "not_connected",
                "action": "Upload a bank statement CSV (no bank login).",
                "transactions": 0}
    currencies = sorted({t.currency for t in txns if t.currency})
    return {"domain": "money", "status": "ok", "transactions": len(txns),
            "from": txns[0].date.isoformat(), "to": txns[-1].date.isoformat(),
            "currencies": currencies}


def report(txns: list[Transaction]) -> dict:
    """Everything the dashboard money panel needs, one JSON-able dict."""
    return {"status": domain_status(txns),
            "monthly": monthly_summary(txns),
            "subscriptions": scan_subscriptions(txns),
            "tax": tax_tracker(txns),
            "anomalies": flag_anomalies(txns)}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps(domain_status([]), indent=2))
        print("usage: python3 src/money.py statement.csv", file=sys.stderr)
        raise SystemExit(0)
    with open(sys.argv[1], encoding="utf-8-sig") as fh:
        parsed = parse_statement_csv(fh.read())
    out = report(parsed.transactions)
    out["parse"] = {"skipped": parsed.skipped, "errors": parsed.errors[:10],
                    "columns": parsed.columns}
    print(json.dumps(out, indent=2))
