"""Phase 4 predictive alerts. Deterministic, evidence-carrying forecasts.

Every prediction states its evidence, a confidence, and the not-advice
label. Thin data produces no prediction, never an invented one.
"""
from __future__ import annotations

import statistics
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Protocol

NOT_ADVICE = "Not advice — a forecast from your own recorded data."


@dataclass
class Prediction:
    kind: str            # deadline | cashflow | health | opportunity
    title: str
    when: str = ""       # ISO date, "" if not date-shaped
    confidence: float = 0.0   # 0..1, from evidence quantity/consistency
    evidence: list[str] = field(default_factory=list)
    label: str = NOT_ADVICE

    def to_dict(self) -> dict:
        return asdict(self)


def _d(s: str) -> date:
    return date.fromisoformat(s)


def forecast_deadlines(events: list[dict], today: date | None = None) -> dict:
    """events: [{name, date}] past occurrences. Predict the next one per name
    from the median interval. Needs >=2 occurrences; else listed honestly."""
    today = today or date.today()
    by_name: dict[str, list[date]] = {}
    for e in events:
        by_name.setdefault(e["name"], []).append(_d(e["date"]))
    predictions, insufficient = [], []
    for name, dates in sorted(by_name.items()):
        dates.sort()
        if len(dates) < 2:
            insufficient.append({"name": name, "occurrences": len(dates),
                                 "needs": "at least 2 recorded occurrences"})
            continue
        intervals = [(b - a).days for a, b in zip(dates, dates[1:])]
        step = int(statistics.median(intervals))
        nxt = dates[-1] + timedelta(days=step)
        while nxt < today:  # pattern already rolled past: step forward, say so
            nxt += timedelta(days=step)
        spread = statistics.pstdev(intervals) if len(intervals) > 1 else 0
        confidence = round(max(0.2, min(0.95,
                             0.5 + 0.1 * len(dates) - (spread / step if step else 1) * 0.3)), 2)
        predictions.append(Prediction(
            kind="deadline", title=f"{name} likely due again",
            when=nxt.isoformat(), confidence=confidence,
            evidence=[f"{len(dates)} past occurrences, last {dates[-1].isoformat()}",
                      f"median interval {step} days (intervals: {intervals})"]))
    predictions.sort(key=lambda p: p.when)
    return {"predictions": [p.to_dict() for p in predictions],
            "insufficient_data": insufficient}


def cashflow_projection(monthly: list[dict], months_ahead: int = 3,
                        starting_balance: float | None = None) -> dict:
    """monthly: [{month: 'YYYY-MM', income, expenses}] oldest first.
    Least-squares trend on net. Needs >=3 months; currency is the user's,
    never assumed. Projection is arithmetic on supplied figures only."""
    if len(monthly) < 3:
        return {"predictions": [], "insufficient_data":
                [{"needs": "at least 3 monthly summaries", "have": len(monthly)}]}
    nets = [float(m["income"]) - float(m["expenses"]) for m in monthly]
    n = len(nets); xs = list(range(n))
    mx, my = statistics.mean(xs), statistics.mean(nets)
    denom = sum((x - mx) ** 2 for x in xs) or 1
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, nets)) / denom
    intercept = my - slope * mx
    resid = [y - (intercept + slope * x) for x, y in zip(xs, nets)]
    noise = statistics.pstdev(resid) if n > 1 else 0
    confidence = round(max(0.2, min(0.9, 0.4 + 0.05 * n -
                       (noise / (abs(my) + noise) if (abs(my) + noise) else 0) * 0.3)), 2)
    out, balance = [], starting_balance
    for k in range(1, months_ahead + 1):
        net = intercept + slope * (n - 1 + k)
        if balance is not None:
            balance = round(balance + net, 2)
        out.append(Prediction(
            kind="cashflow",
            title=f"Projected net {net:+.2f} in {k} month(s)"
                  + (f"; balance {balance:.2f}" if balance is not None else ""),
            confidence=confidence,
            evidence=[f"{n} monthly summaries, net trend {slope:+.2f}/month",
                      f"latest month {monthly[-1]['month']} net {nets[-1]:+.2f}"]))
    return {"predictions": [p.to_dict() for p in out], "insufficient_data": []}


def health_trend_flags(series: dict[str, list[float]],
                       threshold_pct: float = 10.0) -> dict:
    """Flag metrics whose recent half moved vs the earlier half.
    A flag to look, never a diagnosis. Needs >=4 points per metric."""
    flags, insufficient = [], []
    for metric, values in sorted(series.items()):
        if len(values) < 4:
            insufficient.append({"metric": metric, "points": len(values),
                                 "needs": "at least 4 recorded points"})
            continue
        half = len(values) // 2
        early, recent = statistics.mean(values[:half]), statistics.mean(values[-half:])
        if early == 0:
            continue
        change = (recent - early) / abs(early) * 100
        if abs(change) >= threshold_pct:
            flags.append(Prediction(
                kind="health",
                title=f"{metric} {'up' if change > 0 else 'down'} {abs(change):.1f}% "
                      f"(recent average vs earlier) — worth a look, not a diagnosis",
                confidence=round(min(0.9, 0.4 + 0.05 * len(values)), 2),
                evidence=[f"{len(values)} recorded points",
                          f"earlier average {early:.2f}, recent average {recent:.2f}"]))
    return {"predictions": [p.to_dict() for p in flags],
            "insufficient_data": insufficient}


class OpportunityScanner(Protocol):
    """Plug-in point: scanners read the user's own records and return
    evidence-carrying opportunities. No scanner may invent a price,
    quote or saving it did not read from supplied data."""
    name: str
    def scan(self, context: dict) -> list[Prediction]: ...


class RenewalScanner:
    """Flags renewals/subscriptions ending inside a window, using only
    records supplied in context['renewals']: [{name, renews_on, cost?}]."""
    name = "renewals"

    def __init__(self, window_days: int = 45):
        self.window_days = window_days

    def scan(self, context: dict) -> list[Prediction]:
        today = context.get("today") or date.today()
        out = []
        for r in context.get("renewals", []):
            due = _d(r["renews_on"]); days = (due - today).days
            if 0 <= days <= self.window_days:
                cost = f", recorded cost {r['cost']}" if r.get("cost") is not None else ""
                out.append(Prediction(
                    kind="opportunity",
                    title=f"{r['name']} renews in {days} day(s) — compare before it rolls",
                    when=due.isoformat(), confidence=0.9,
                    evidence=[f"recorded renewal date {r['renews_on']}{cost}"]))
        return sorted(out, key=lambda p: p.when)


def run_scanners(scanners: list[OpportunityScanner], context: dict) -> dict:
    found: list[Prediction] = []
    for s in scanners:
        found += s.scan(context)
    return {"predictions": [p.to_dict() for p in found],
            "scanners_run": [s.name for s in scanners]}
