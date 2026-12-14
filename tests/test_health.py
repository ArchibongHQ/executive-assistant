import json, pathlib, sys, tempfile, os
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
from health import HealthData, parse_export_xml, parse_json, summarize

XML = """<?xml version="1.0"?>
<HealthData>
 <Record type="HKQuantityTypeIdentifierStepCount" unit="count" value="4000"
   startDate="2026-12-12 08:00:00 +0100" endDate="2026-12-12 09:00:00 +0100"/>
 <Record type="HKQuantityTypeIdentifierStepCount" unit="count" value="6000"
   startDate="2026-12-13 08:00:00 +0100" endDate="2026-12-13 09:00:00 +0100"/>
 <Record type="HKQuantityTypeIdentifierHeartRate" unit="count/min" value="60"
   startDate="2026-12-13 08:00:00 +0100" endDate="2026-12-13 08:01:00 +0100"/>
 <Record type="HKQuantityTypeIdentifierHeartRate" unit="count/min" value="80"
   startDate="2026-12-13 09:00:00 +0100" endDate="2026-12-13 09:01:00 +0100"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis"
   value="HKCategoryValueSleepAnalysisAsleepCore"
   startDate="2026-12-12 23:00:00 +0100" endDate="2026-12-13 07:00:00 +0100"/>
 <Record type="HKCategoryTypeIdentifierSleepAnalysis"
   value="HKCategoryValueSleepAnalysisInBed"
   startDate="2026-12-12 22:30:00 +0100" endDate="2026-12-12 23:00:00 +0100"/>
 <Record type="HKQuantityTypeIdentifierBodyMass" unit="kg" value="70"
   startDate="2026-12-13 08:00:00 +0100" endDate="2026-12-13 08:01:00 +0100"/>
 <Workout workoutActivityType="HKWorkoutActivityTypeRunning" duration="30"
   startDate="2026-12-13 06:00:00 +0100" endDate="2026-12-13 06:30:00 +0100">
   <WorkoutStatistics type="HKQuantityTypeIdentifierDistanceWalkingRunning" sum="5.0"/>
 </Workout>
</HealthData>"""

def _xml_data():
    with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as f:
        f.write(XML); path = f.name
    try:
        return parse_export_xml(path)
    finally:
        os.unlink(path)

def test_xml_summary():
    s = summarize(_xml_data())
    assert s["state"] == "connected"
    assert s["steps"] == {"days": 2, "total": 10000,
                          "daily_average": 5000, "best_day": "2026-12-13"}
    assert s["sleep"] == {"nights": 1, "average_hours": 8.0}
    assert s["heart_rate_bpm"]["average"] == 70
    assert s["workouts_by_activity"]["Running"] == {"count": 1, "minutes": 30}

def test_unrelated_record_types_ignored():
    assert all("BodyMass" not in r.type for r in _xml_data().records)

def test_json_round_trip_shape():
    payload = {"records": [
        {"type": "HKQuantityTypeIdentifierStepCount", "value": 3000,
         "unit": "count", "start": "2026-12-13T08:00:00",
         "end": "2026-12-13T09:00:00"}],
        "workouts": [{"activity": "Cycling", "duration_min": 45,
                      "start": "2026-12-13T06:00:00",
                      "end": "2026-12-13T06:45:00"}]}
    s = summarize(parse_json(json.dumps(payload)))
    assert s["steps"]["total"] == 3000
    assert s["workouts_by_activity"]["Cycling"]["minutes"] == 45

def test_empty_is_honest_not_connected():
    s = summarize(HealthData())
    assert s["state"] == "not_connected" and s["records"] == 0
    assert "steps" not in s  # no invented numbers

if __name__ == "__main__":
    for n in sorted(dir()):
        if n.startswith("test_"):
            globals()[n](); print(n, "PASS")
