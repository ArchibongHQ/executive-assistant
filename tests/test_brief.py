import sys, pathlib
from datetime import date
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
import brief

def test_brief_sections_buckets_and_escaping():
    b = brief.compose_brief(
        date(2026, 12, 14), overnight=["3 triaged"],
        approvals=[{"subject": "<b>Invoice</b>", "bucket": "money"}],
        coming_up=[{"name": "Renewal", "date": "2026-12-20"},
                   {"name": "Trip", "date": "2027-02-01"},
                   {"name": "Past", "date": "2026-12-01"}],
        heartbeat={"state": "amber", "misses": 4})
    assert b["counts"] == {"overnight": 1, "approvals": 1, "next_7": 1,
                           "next_30": 0, "next_90": 1, "heartbeat_state": "amber"}
    assert "4 missed pings" in b["text"] and "&lt;b&gt;" in b["html"]

def test_empty_brief_is_honest():
    b = brief.compose_brief(date(2026, 12, 14))
    assert "Nothing new recorded" in b["text"] and "Queue is clear" in b["text"]
    assert "Heartbeat: unknown" in b["text"]
