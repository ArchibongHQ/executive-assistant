import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
from triage import ApprovalQueue, Heartbeat, classify

def test_deadline_beats_newsletter():
    i = classify("Renewal deadline — weekly digest inside")
    assert i.bucket == "deadline" and i.needs_approval()

def test_money_and_papers():
    assert classify("Invoice payment receipt").bucket == "money"
    assert classify("Passport expiry reminder").bucket in {"deadline", "papers"}

def test_queue_orders_and_decides():
    q = ApprovalQueue()
    q.add(classify("Weekly digest")); q.add(classify("Tax deadline due"))
    assert q.pending()[0].bucket == "deadline"
    q.decide(q.pending()[0].id, approve=True)
    assert len(q.pending()) == 1

def test_heartbeat_states():
    h = Heartbeat(60); assert h.ping(0)["state"] == "ok"
    assert h.ping(60)["misses"] == 0
    assert h.ping(60 + 60 * 5)["state"] == "amber"
    assert h.ping(60 + 60 * 5 + 60 * 12)["state"] == "alert"

def test_unknown_is_review_not_archive():
    i = classify("Hello there")
    assert i.bucket == "other" and i.action == "review"

def test_provider_disabled_without_key(monkeypatch=None):
    import os, sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
    os.environ.pop("EA_API_KEY", None)
    from providers import Provider
    assert not Provider(model="m").enabled

def test_mcp_write_tools_need_user_token():
    import sys, pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
    from mcp_server import call
    assert "error" in call("decide_approval", {"id": "q0001", "approve": True})
    assert call("heartbeat", {})["state"] == "ok"
