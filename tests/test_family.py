import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
from family import Household

def _house():
    h = Household(); owner = h.add_owner("Owner", now=1000.0)
    return h, owner

def test_owner_full_access_member_sensitive_hidden():
    h, o = _house()
    m = h.invite(o.id, "Partner", now=1000.0); h.accept(m.id, now=1001.0)
    assert h.can(o.id, "money", "admin")
    assert h.can(m.id, "house", "read") and not h.can(m.id, "house", "write")
    assert not h.can(m.id, "money", "read") and not h.can(m.id, "health", "read")

def test_invite_states_and_expiry():
    h, o = _house()
    a = h.invite(o.id, "A", ttl_s=10, now=1000.0)
    assert not h.can(a.id, "house", "read")  # not accepted yet
    try:
        h.accept(a.id, now=2000.0); assert False
    except ValueError:
        assert h.members[a.id].status == "expired"
    b = h.invite(o.id, "B", now=1000.0); h.decline(b.id, now=1001.0)
    assert h.members[b.id].status == "declined"
    c = h.invite(o.id, "C", now=1000.0); h.accept(c.id, now=1001.0)
    h.revoke(o.id, c.id, now=1002.0)
    assert not h.can(c.id, "house", "read")

def test_only_invitee_accepts_and_owner_protected():
    h, o = _house()
    m = h.invite(o.id, "M", now=1000.0)
    try:
        h._transition(m.id, "accepted", o.id, 1001.0); assert False
    except PermissionError:
        pass
    for fn in (lambda: h.set_role(o.id, o.id, "member"),
               lambda: h.revoke(o.id, o.id),
               lambda: h.invite(o.id, "X", role="owner")):
        try:
            fn(); assert False
        except (ValueError, PermissionError):
            pass

def test_permission_override_and_audit():
    h, o = _house()
    m = h.invite(o.id, "M", now=1000.0); h.accept(m.id, now=1001.0)
    h.set_permission(o.id, m.id, "money", "read", now=1002.0)
    assert h.can(m.id, "money", "read") and not h.can(m.id, "money", "write")
    assert h.matrix()[m.id]["money"] == "read"
    events = [e["event"] for e in h.audit]
    assert events == ["owner_added", "invited", "invite_accepted",
                      "permission_changed"]
    try:
        h.set_permission(m.id, m.id, "money", "admin"); assert False
    except PermissionError:
        pass
