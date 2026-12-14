import os, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
import emergency

def pack():
    return emergency.EmergencyPack(
        contacts=[{"name": "A", "relation": "family", "phone": "000"}],
        documents=[{"name": "Passport", "kind": "id", "location": "vault"}],
        medical={"blood_type": "O+"})

def test_export_needs_owner_token():
    os.environ.pop("EA_OWNER_TOKEN", None)
    assert "error" in emergency.export_bundle(pack(), "anything", "2026-12-14T06:00:00")
    os.environ["EA_OWNER_TOKEN"] = "secret"
    assert "error" in emergency.export_bundle(pack(), "wrong", "2026-12-14T06:00:00")
    ok = emergency.export_bundle(pack(), "secret", "2026-12-14T06:00:00")
    assert ok["bundle"]["sha256"] and ok["warning"]

def test_gaps_named_and_summary_redacted():
    view = pack().summary_view()
    assert view["ready"] and "medical.allergies" in view["missing"]
    assert "O+" not in str(view) and "000" not in str(view)
