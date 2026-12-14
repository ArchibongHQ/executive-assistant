"""Allowlisted Apple Shortcuts action registry.

The EA never runs a shortcut itself and never accepts one it does not know:
a request returns a decision (refused / needs approval / cleared to run)
for the phone bridge to act on. Unknown shortcut = refused, always.
High-risk actions always need a human yes, whatever the registry says.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

RISK_TIERS = ("low", "medium", "high")


@dataclass
class Shortcut:
    name: str
    description: str = ""
    risk: str = "medium"
    approval_required: bool = True

    def __post_init__(self):
        if self.risk not in RISK_TIERS:
            raise ValueError(f"unknown risk tier {self.risk!r}")
        if self.risk == "high":
            self.approval_required = True  # cannot be configured away


# Seed allowlist from the README phone plan. Owners edit via register().
DEFAULTS = [
    Shortcut("log_expense", "Log an expense from the phone", "low", False),
    Shortcut("scan_document", "Scan a document into the vault", "low", False),
    Shortcut("health_export", "Export health data to the EA", "medium", True),
    Shortcut("family_update", "Share an update with the household", "medium", True),
    Shortcut("car_action", "Car action (lock, locate, service)", "high", True),
    Shortcut("house_action", "House action (locks, alarms, appliances)", "high", True),
]


@dataclass
class ShortcutRegistry:
    shortcuts: dict = field(default_factory=dict)  # name -> Shortcut
    audit: list = field(default_factory=list)

    @classmethod
    def with_defaults(cls) -> "ShortcutRegistry":
        r = cls()
        for s in DEFAULTS:
            r.shortcuts[s.name] = Shortcut(s.name, s.description, s.risk,
                                           s.approval_required)
        return r

    def register(self, shortcut: Shortcut, actor_role: str) -> Shortcut:
        """Only owner/admin may extend the allowlist."""
        if actor_role not in ("owner", "admin"):
            raise PermissionError("only owner/admin can allowlist shortcuts")
        self.shortcuts[shortcut.name] = shortcut
        self.audit.append({"ts": time.time(), "event": "registered",
                           "name": shortcut.name, "risk": shortcut.risk})
        return shortcut

    def remove(self, name: str, actor_role: str) -> None:
        if actor_role not in ("owner", "admin"):
            raise PermissionError("only owner/admin can remove shortcuts")
        self.shortcuts.pop(name, None)
        self.audit.append({"ts": time.time(), "event": "removed", "name": name})

    def request(self, name: str, args: dict | None = None,
                approved: bool = False) -> dict:
        """Decide, never execute. `approved` = a human already said yes in
        the approval queue; without it, approval-required actions stop here."""
        s = self.shortcuts.get(name)
        if s is None:
            decision = {"name": name, "decision": "refused",
                        "reason": "not on the allowlist"}
        elif s.approval_required and not approved:
            decision = {"name": name, "decision": "needs_approval",
                        "risk": s.risk, "args": args or {}}
        else:
            decision = {"name": name, "decision": "cleared",
                        "risk": s.risk, "args": args or {}}
        self.audit.append({"ts": time.time(), "event": "requested",
                           **{k: decision[k] for k in ("name", "decision")}})
        return decision
