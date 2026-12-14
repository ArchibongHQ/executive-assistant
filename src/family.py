"""Family sharing: members, roles, per-domain permissions, invites, audit.

Deterministic and in-memory; persistence is the caller's job (Life Graph DB).
Sharing is a high-risk action: changing who can see a domain must go through
the approval queue / owner token at the tool layer. This module only decides
*whether* a member may read or write a domain, and records every change.
No personal data is baked in: members are created by the owner at runtime.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

ROLES = ("owner", "admin", "member", "viewer")
DOMAINS = ("health", "routine", "family", "kids", "money", "tax", "documents",
           "papers", "cars", "house", "insurance", "legal", "work", "travel",
           "shopping", "subscriptions", "security", "learning", "emergency")
LEVELS = {"none": 0, "read": 1, "write": 2, "admin": 3}
# Default permission per role, before per-member overrides. Money, health,
# papers and security stay owner/admin-only until the owner shares them.
_SENSITIVE = {"health", "money", "tax", "papers", "security", "legal"}
ROLE_DEFAULTS = {
    "owner": {d: "admin" for d in DOMAINS},
    "admin": {d: ("read" if d in _SENSITIVE else "write") for d in DOMAINS},
    "member": {d: ("none" if d in _SENSITIVE else "read") for d in DOMAINS},
    "viewer": {d: ("none" if d in _SENSITIVE else "read") for d in DOMAINS},
}
INVITE_STATES = ("invited", "accepted", "declined", "revoked", "expired")


@dataclass
class Member:
    id: str
    name: str
    role: str = "member"
    status: str = "invited"  # one of INVITE_STATES; owner starts accepted
    permissions: dict = field(default_factory=dict)  # domain -> level override
    invited_by: str = ""
    invited_at: float = 0.0
    expires_at: float = 0.0  # 0 = invite does not expire


@dataclass
class Household:
    members: dict = field(default_factory=dict)  # id -> Member
    audit: list = field(default_factory=list)    # append-only dicts
    _seq: int = 0

    # -- internals ---------------------------------------------------------
    def _log(self, actor: str, event: str, detail: str, now: float) -> None:
        self.audit.append({"ts": now, "actor": actor, "event": event,
                           "detail": detail})

    def _get(self, member_id: str) -> Member:
        if member_id not in self.members:
            raise KeyError(member_id)
        return self.members[member_id]

    def _require(self, actor_id: str, roles: tuple) -> Member:
        actor = self._get(actor_id)
        if actor.status != "accepted" or actor.role not in roles:
            raise PermissionError(f"{actor_id} may not do this (needs {roles})")
        return actor

    # -- membership --------------------------------------------------------
    def add_owner(self, name: str, now: float | None = None) -> Member:
        if any(m.role == "owner" for m in self.members.values()):
            raise ValueError("household already has an owner")
        now = time.time() if now is None else now
        self._seq += 1
        owner = Member(id=f"m{self._seq:04d}", name=name, role="owner",
                       status="accepted")
        self.members[owner.id] = owner
        self._log(owner.id, "owner_added", name, now)
        return owner

    def invite(self, actor_id: str, name: str, role: str = "member",
               ttl_s: float = 7 * 86400, now: float | None = None) -> Member:
        self._require(actor_id, ("owner", "admin"))
        if role not in ROLES or role == "owner":
            raise ValueError(f"cannot invite as {role!r}")
        now = time.time() if now is None else now
        self._seq += 1
        m = Member(id=f"m{self._seq:04d}", name=name, role=role,
                   status="invited", invited_by=actor_id, invited_at=now,
                   expires_at=now + ttl_s if ttl_s else 0.0)
        self.members[m.id] = m
        self._log(actor_id, "invited", f"{m.id} as {role}", now)
        return m

    def _transition(self, member_id: str, to: str, actor_id: str,
                    now: float | None) -> Member:
        now = time.time() if now is None else now
        m = self._get(member_id)
        if to in ("accepted", "declined"):
            if actor_id != member_id:
                raise PermissionError("only the invitee can accept or decline")
            if m.status != "invited":
                raise ValueError(f"invite is {m.status}, not invited")
            if m.expires_at and now > m.expires_at:
                m.status = "expired"
                self._log(actor_id, "invite_expired", m.id, now)
                raise ValueError("invite expired")
        elif to == "revoked":
            self._require(actor_id, ("owner", "admin"))
            if m.role == "owner":
                raise ValueError("the owner cannot be revoked")
        m.status = to
        self._log(actor_id, f"invite_{to}", m.id, now)
        return m

    def accept(self, member_id: str, now: float | None = None) -> Member:
        return self._transition(member_id, "accepted", member_id, now)

    def decline(self, member_id: str, now: float | None = None) -> Member:
        return self._transition(member_id, "declined", member_id, now)

    def revoke(self, actor_id: str, member_id: str,
               now: float | None = None) -> Member:
        return self._transition(member_id, "revoked", actor_id, now)

    def set_role(self, actor_id: str, member_id: str, role: str,
                 now: float | None = None) -> Member:
        self._require(actor_id, ("owner",))
        if role not in ROLES:
            raise ValueError(f"unknown role {role!r}")
        m = self._get(member_id)
        if m.role == "owner" and role != "owner":
            raise ValueError("cannot demote the owner")
        m.role = role
        self._log(actor_id, "role_changed", f"{m.id} -> {role}",
                  time.time() if now is None else now)
        return m

    # -- permissions -------------------------------------------------------
    def set_permission(self, actor_id: str, member_id: str, domain: str,
                       level: str, now: float | None = None) -> Member:
        """Sharing change: owner/admin only; tool layer must also queue it
        for approval (share is always-approve in triage.ALWAYS_APPROVE)."""
        self._require(actor_id, ("owner", "admin"))
        if domain not in DOMAINS:
            raise ValueError(f"unknown domain {domain!r}")
        if level not in LEVELS:
            raise ValueError(f"unknown level {level!r}")
        m = self._get(member_id)
        if m.role == "owner":
            raise ValueError("owner permissions are always admin")
        m.permissions[domain] = level
        self._log(actor_id, "permission_changed",
                  f"{m.id} {domain}={level}",
                  time.time() if now is None else now)
        return m

    def level(self, member_id: str, domain: str) -> str:
        if domain not in DOMAINS:
            raise ValueError(f"unknown domain {domain!r}")
        m = self._get(member_id)
        if m.status != "accepted":
            return "none"
        return m.permissions.get(domain, ROLE_DEFAULTS[m.role][domain])

    def can(self, member_id: str, domain: str, need: str = "read") -> bool:
        if need not in LEVELS:
            raise ValueError(f"unknown level {need!r}")
        return LEVELS[self.level(member_id, domain)] >= LEVELS[need]

    def matrix(self) -> dict:
        """{member_id: {domain: level}} for accepted members, for the UI."""
        return {mid: {d: self.level(mid, d) for d in DOMAINS}
                for mid, m in self.members.items() if m.status == "accepted"}
