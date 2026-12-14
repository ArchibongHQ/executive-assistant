"""Car / house / insurance registers feeding coming-up alerts.

Deterministic date maths only. Each register entry carries due dates;
`coming_up` merges every register into one sorted alert list the dashboard
timeline and the daily brief consume. Unknown dates stay unknown (None) —
never invented. Amounts are optional and never computed on here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta


def _parse(d: str | date | None) -> date | None:
    if d is None or isinstance(d, date):
        return d
    return date.fromisoformat(d)  # raises ValueError on bad input, on purpose


@dataclass
class DueEvent:
    register: str        # cars | house | insurance
    item: str            # e.g. the car's label
    kind: str            # service | insurance | registration | warranty | ...
    due: date
    days_left: int       # negative = overdue
    owner_member_id: str = ""

    @property
    def urgency(self) -> int:
        """Score aligned with triage: overdue/deadline-grade first."""
        if self.days_left < 0:
            return 100
        if self.days_left <= 7:
            return 90
        if self.days_left <= 30:
            return 75
        return 50


def _next_due(due: date | None, interval_days: int, today: date) -> date | None:
    """Roll a recurring due date forward to its next occurrence."""
    if due is None:
        return None
    if interval_days and due < today:
        missed = (today - due).days
        due += timedelta(days=interval_days * (missed // interval_days + 1))
    return due


@dataclass
class Car:
    label: str
    service_due: str | date | None = None
    insurance_due: str | date | None = None
    registration_due: str | date | None = None
    owner_member_id: str = ""

    def events(self, today: date) -> list[DueEvent]:
        out = []
        for kind, raw in (("service", self.service_due),
                          ("insurance", self.insurance_due),
                          ("registration", self.registration_due)):
            due = _parse(raw)
            if due:
                out.append(DueEvent("cars", self.label, kind, due,
                                    (due - today).days, self.owner_member_id))
        return out


@dataclass
class HouseItem:
    label: str
    kind: str = "maintenance"  # maintenance | warranty | utility
    due: str | date | None = None
    interval_days: int = 0     # >0 = recurring (utilities, servicing)
    owner_member_id: str = ""

    def events(self, today: date) -> list[DueEvent]:
        if self.kind not in ("maintenance", "warranty", "utility"):
            raise ValueError(f"unknown house item kind {self.kind!r}")
        due = _next_due(_parse(self.due), self.interval_days, today)
        if not due:
            return []
        return [DueEvent("house", self.label, self.kind, due,
                         (due - today).days, self.owner_member_id)]


@dataclass
class Policy:
    label: str                 # e.g. "home insurance" — user-supplied
    kind: str = "general"      # car | home | health | life | travel | general
    renewal_due: str | date | None = None
    owner_member_id: str = ""

    def events(self, today: date) -> list[DueEvent]:
        due = _parse(self.renewal_due)
        if not due:
            return []
        return [DueEvent("insurance", self.label, f"{self.kind} renewal",
                         due, (due - today).days, self.owner_member_id)]


@dataclass
class Registers:
    cars: list = field(default_factory=list)
    house: list = field(default_factory=list)
    policies: list = field(default_factory=list)

    def coming_up(self, today: str | date, horizon_days: int = 90,
                  member_id: str | None = None) -> list[DueEvent]:
        """All due events within horizon (overdue always included), soonest
        first. member_id filters to that member's items plus unassigned."""
        today = _parse(today)
        events: list[DueEvent] = []
        for item in (*self.cars, *self.house, *self.policies):
            events.extend(item.events(today))
        events = [e for e in events if e.days_left <= horizon_days]
        if member_id is not None:
            events = [e for e in events
                      if e.owner_member_id in ("", member_id)]
        return sorted(events, key=lambda e: (e.days_left, e.register, e.item))
