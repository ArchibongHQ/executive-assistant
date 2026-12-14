"""Apple Health export parser: steps, sleep, heart rate, workouts.

Input is the user's own export (Health app > profile > Export All
Health Data > export.xml), or a JSON list of the same records from a
sync shortcut. Deterministic arithmetic only; no model, no invented
values. No records = honest not_connected state.
"""
from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

STEP = "HKQuantityTypeIdentifierStepCount"
HEART = "HKQuantityTypeIdentifierHeartRate"
SLEEP = "HKCategoryTypeIdentifierSleepAnalysis"


@dataclass
class Record:
    type: str
    value: float | None
    unit: str
    start: datetime
    end: datetime
    source: str = ""


@dataclass
class Workout:
    activity: str
    start: datetime
    end: datetime
    duration_min: float = 0.0
    distance_km: float | None = None
    energy_kcal: float | None = None


@dataclass
class HealthData:
    records: list[Record] = field(default_factory=list)
    workouts: list[Workout] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.records and not self.workouts


def _dt(text: str) -> datetime:
    text = text.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S %z", "%Y-%m-%dT%H:%M:%S%z",
                "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text.replace(":", "", 1)
                                     if fmt.endswith("%z") and text[-3] == ":"
                                     else text, fmt)
        except ValueError:
            continue
    return datetime.fromisoformat(text)


def _float(text) -> float | None:
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def parse_export_xml(path: str) -> HealthData:
    """Stream-parse export.xml (can be hundreds of MB; never load whole)."""
    data = HealthData()
    for _event, el in ET.iterparse(path, events=("end",)):
        if el.tag == "Record":
            rtype = el.get("type", "")
            if rtype in (STEP, HEART, SLEEP):
                raw = el.get("value", "")
                value = _float(raw)
                if rtype == SLEEP:
                    # Count asleep stages only; in-bed/awake are not sleep.
                    value = 1.0 if "Asleep" in raw or raw == "" else 0.0
                data.records.append(Record(
                    type=rtype, value=value, unit=el.get("unit", ""),
                    start=_dt(el.get("startDate")), end=_dt(el.get("endDate")),
                    source=el.get("sourceName", "")))
        elif el.tag == "Workout":
            dist = energy = None
            for stat in el.iter("WorkoutStatistics"):
                if stat.get("type", "").endswith("DistanceWalkingRunning"):
                    dist = _float(stat.get("sum"))
                if stat.get("type", "").endswith("ActiveEnergyBurned"):
                    energy = _float(stat.get("sum"))
            data.workouts.append(Workout(
                activity=el.get("workoutActivityType", "").replace(
                    "HKWorkoutActivityType", ""),
                start=_dt(el.get("startDate")), end=_dt(el.get("endDate")),
                duration_min=_float(el.get("duration")) or 0.0,
                distance_km=dist, energy_kcal=energy))
        el.clear()
    return data


def parse_json(text: str) -> HealthData:
    """JSON shape: {"records": [{type,value,unit,start,end,source}],
    "workouts": [{activity,start,end,duration_min,...}]}"""
    raw = json.loads(text)
    data = HealthData()
    for r in raw.get("records", []):
        value = _float(r.get("value"))
        if r.get("type") == SLEEP and value is None:
            value = 1.0 if "Asleep" in str(r.get("value", "")) else 0.0
        data.records.append(Record(
            type=r["type"], value=value, unit=r.get("unit", ""),
            start=_dt(r["start"]), end=_dt(r["end"]),
            source=r.get("source", "")))
    for w in raw.get("workouts", []):
        data.workouts.append(Workout(
            activity=w.get("activity", ""), start=_dt(w["start"]),
            end=_dt(w["end"]), duration_min=_float(w.get("duration_min")) or 0.0,
            distance_km=_float(w.get("distance_km")),
            energy_kcal=_float(w.get("energy_kcal"))))
    return data


def _round(x: float | None, places: int = 1) -> float | None:
    return None if x is None else round(x, places)


def summarize(data: HealthData) -> dict:
    if data.empty:
        return {"state": "not_connected", "records": 0, "workouts": 0,
                "connect": "export from the Health app (profile > Export "
                           "All Health Data) or allow the Health sync "
                           "permission on the phone"}
    steps_by_day: dict[str, float] = defaultdict(float)
    sleep_by_night: dict[str, float] = defaultdict(float)
    heart: list[float] = []
    for r in data.records:
        if r.type == STEP and r.value:
            steps_by_day[r.start.date().isoformat()] += r.value
        elif r.type == HEART and r.value:
            heart.append(r.value)
        elif r.type == SLEEP and r.value:
            hours = (r.end - r.start).total_seconds() / 3600
            # Night is keyed by the date sleep started (evening side).
            sleep_by_night[r.start.date().isoformat()] += hours
    by_activity: dict[str, dict] = {}
    for w in data.workouts:
        slot = by_activity.setdefault(w.activity, {"count": 0, "minutes": 0.0})
        slot["count"] += 1
        slot["minutes"] += w.duration_min
    stamps = [r.start for r in data.records] + [w.start for w in data.workouts]
    return {
        "state": "connected",
        "records": len(data.records),
        "workouts": len(data.workouts),
        "range": {"from": min(stamps).date().isoformat(),
                  "to": max(stamps).date().isoformat()},
        "steps": {"days": len(steps_by_day),
                  "total": int(sum(steps_by_day.values())),
                  "daily_average": _round(
                      sum(steps_by_day.values()) / len(steps_by_day), 0)
                  if steps_by_day else None,
                  "best_day": max(steps_by_day, key=steps_by_day.get)
                  if steps_by_day else None},
        "sleep": {"nights": len(sleep_by_night),
                  "average_hours": _round(
                      sum(sleep_by_night.values()) / len(sleep_by_night), 2)
                  if sleep_by_night else None},
        "heart_rate_bpm": {"samples": len(heart),
                           "average": _round(sum(heart) / len(heart), 0)
                           if heart else None,
                           "min": _round(min(heart), 0) if heart else None,
                           "max": _round(max(heart), 0) if heart else None},
        "workouts_by_activity": {
            k: {"count": v["count"], "minutes": _round(v["minutes"], 0)}
            for k, v in sorted(by_activity.items())},
    }


if __name__ == "__main__":
    print(json.dumps(summarize(HealthData()), indent=2))
