"""Synthetic demo data only — invented merchants, amounts and dates."""
import pathlib
import sys
from decimal import Decimal

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
from money import (domain_status, flag_anomalies, monthly_summary,  # noqa: E402
                   parse_amount, parse_statement_csv, scan_subscriptions,
                   tax_tracker)

# Demo statement: preamble line, debit/credit columns, varied formats.
DEMO_CSV = """Demo Bank statement export (synthetic)
Transaction Date,Narration,Debit,Credit,Currency,Balance
2026-01-01,ACME LTD SALARY,,3000.00,USD,3000.00
05/01/2026,DEMO SUPERMARKET,120.50,,USD,2879.50
2026-01-06,STREAMFLIX SUBSCRIPTION,15.00,,USD,2864.50
2026-01-07,TRANSFER OWN ACCOUNT,500.00,,USD,2364.50
2026-01-10,RENT DEMO PROPERTIES,900.00,,USD,1464.50
2026-01-15,INCOME TAX HMRC,400.00,,USD,1064.50
2026-01-20,CHARITY DEMO FOUNDATION DONATION,50.00,,USD,1014.50
2026-02-01,ACME LTD SALARY,,3000.00,USD,4014.50
2026-02-05,DEMO SUPERMARKET,100.00,,USD,3914.50
2026-02-06,STREAMFLIX SUBSCRIPTION,15.00,,USD,3899.50
2026-02-10,RENT DEMO PROPERTIES,900.00,,USD,2999.50
2026-03-06,STREAMFLIX SUBSCRIPTION,15.00,,USD,2984.50
2026-03-08,BANK FEE,25.00,,USD,2959.50
2026-03-09,DEMO SUPERMARKET,80.00,,USD,2879.50
2026-03-09,DEMO SUPERMARKET,80.00,,USD,2799.50
not-a-date,BROKEN ROW,10.00,,USD,
"""

SIGNED_CSV = """Date,Description,Amount
2026-01-02,Coffee demo cafe,(4.50)
2026-01-03,Refund demo store,"1,200.00 CR"
2026-01-04,Electric utility bill,60.00 DR
"""


def _txns():
    return parse_statement_csv(DEMO_CSV).transactions


def test_parse_debit_credit_and_preamble():
    r = parse_statement_csv(DEMO_CSV)
    assert len(r.transactions) == 15
    assert r.skipped == 1
    assert r.transactions[0].amount == Decimal("3000.00")
    assert r.transactions[1].amount == Decimal("-120.50")
    assert r.columns["date"] == "Transaction Date"


def test_parse_signed_amount_formats():
    assert parse_amount("(4.50)") == Decimal("-4.50")
    assert parse_amount("1,200.00 CR") == Decimal("1200.00")
    assert parse_amount("60.00 DR") == Decimal("-60.00")
    assert parse_amount("1.234,56") == Decimal("1234.56")
    assert parse_amount("1234,56") == Decimal("1234.56")
    r = parse_statement_csv(SIGNED_CSV)
    assert [str(t.amount) for t in r.transactions] == ["-4.50", "1200.00", "-60.00"]


def test_categorise_and_user_rule_override():
    cats = {t.description: t.category for t in _txns()}
    assert cats["ACME LTD SALARY"] == "income"
    assert cats["RENT DEMO PROPERTIES"] == "housing"
    assert cats["STREAMFLIX SUBSCRIPTION"] == "subscriptions"
    assert cats["INCOME TAX HMRC"] == "tax"
    r = parse_statement_csv(DEMO_CSV, rules=[("streaming", r"streamflix")])
    assert any(t.category == "streaming" for t in r.transactions)


def test_monthly_summary_excludes_transfers():
    jan = monthly_summary(_txns())[0]
    assert jan["month"] == "2026-01"
    assert jan["income"] == "3000.00"
    # spend excludes the 500 own-account transfer
    assert jan["spend"] == "1485.50"
    assert jan["net"] == "1514.50"
    assert jan["savings_rate_pct"] == "50.5"


def test_subscription_scanner():
    subs = scan_subscriptions(_txns())
    names = {s["merchant"]: s for s in subs}
    assert "streamflix subscription" in names
    s = names["streamflix subscription"]
    assert s["cadence"] == "monthly" and s["count"] == 3
    assert s["estimated_monthly_cost"] == "15.00"
    assert s["total_paid"] == "45.00"
    # rent is monthly too — scanner reports it, user labels it essential
    assert "rent demo properties" in names


def test_tax_tracker():
    tax = tax_tracker(_txns())["2026"]
    assert tax["tax_paid"] == {"income_tax": "400.00"}
    assert tax["income_seen"] == "6000.00"
    assert tax["deduction_candidates"] == {"charity": "50.00"}


def test_anomalies_duplicate_fee_large():
    flags = flag_anomalies(_txns())
    kinds = {f["flag"] for f in flags}
    assert "possible_duplicate" in kinds
    assert "fee" in kinds
    assert "large_charge" in kinds  # rent/tax vs small median spend


def test_honest_empty_state():
    assert domain_status([])["status"] == "not_connected"
    assert monthly_summary([]) == []
    assert scan_subscriptions([]) == []
    bad = parse_statement_csv("hello,world\n1,2\n")
    assert bad.transactions == [] and bad.errors


def test_explicit_column_map():
    csv_text = "When,What,Value\n2026-01-01,Demo salary,100\n"
    r = parse_statement_csv(csv_text, column_map={
        "date": "When", "description": "What", "amount": "Value"})
    assert len(r.transactions) == 1
    assert r.transactions[0].category == "income"
