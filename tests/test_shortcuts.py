import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
from shortcuts import Shortcut, ShortcutRegistry

def test_unknown_shortcut_refused():
    r = ShortcutRegistry.with_defaults()
    assert r.request("delete_everything")["decision"] == "refused"
    assert r.request("")["decision"] == "refused"

def test_low_risk_cleared_high_risk_needs_approval():
    r = ShortcutRegistry.with_defaults()
    assert r.request("log_expense", {"amount": 5})["decision"] == "cleared"
    assert r.request("house_action")["decision"] == "needs_approval"
    assert r.request("house_action", approved=True)["decision"] == "cleared"
    assert r.request("family_update")["decision"] == "needs_approval"

def test_high_risk_approval_cannot_be_configured_away():
    s = Shortcut("unlock_door", risk="high", approval_required=False)
    assert s.approval_required is True

def test_only_owner_admin_extend_allowlist_and_audit():
    r = ShortcutRegistry.with_defaults()
    try:
        r.register(Shortcut("x"), actor_role="member"); assert False
    except PermissionError:
        pass
    r.register(Shortcut("water_plants", risk="low", approval_required=False),
               actor_role="admin")
    assert r.request("water_plants")["decision"] == "cleared"
    r.remove("water_plants", actor_role="owner")
    assert r.request("water_plants")["decision"] == "refused"
    assert [e["event"] for e in r.audit] == ["registered", "requested",
                                             "removed", "requested"]
