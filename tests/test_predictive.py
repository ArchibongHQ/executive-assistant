import sys, pathlib
from datetime import date
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
import predictive as p

def test_deadline_forecast_carries_evidence_and_label():
    r = p.forecast_deadlines(
        [{"name": "Insurance", "date": "2025-01-10"},
         {"name": "Insurance", "date": "2026-01-10"}], today=date(2026, 6, 1))
    pred = r["predictions"][0]
    assert pred["when"] == "2027-01-10" and pred["evidence"]
    assert "Not advice" in pred["label"] and 0 < pred["confidence"] <= 1

def test_thin_data_is_honest_not_invented():
    r = p.forecast_deadlines([{"name": "Solo", "date": "2026-01-01"}])
    assert r["predictions"] == [] and r["insufficient_data"]
    assert p.cashflow_projection([{"month": "2026-01", "income": 1, "expenses": 1}])["predictions"] == []
    assert p.health_trend_flags({"w": [1, 2]})["predictions"] == []

def test_cashflow_and_health_and_renewal():
    months = [{"month": f"2026-0{i}", "income": 1000, "expenses": 800} for i in range(1, 5)]
    assert "balance 700.00" in p.cashflow_projection(months, starting_balance=500)["predictions"][0]["title"]
    flags = p.health_trend_flags({"hr": [60, 61, 60, 68, 69, 70]})["predictions"]
    assert flags and "not a diagnosis" in flags[0]["title"]
    out = p.run_scanners([p.RenewalScanner()],
                         {"today": date(2026, 12, 14),
                          "renewals": [{"name": "Domain", "renews_on": "2027-01-01"}]})
    assert out["predictions"][0]["kind"] == "opportunity"
