import pathlib, sys
from datetime import date
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
from vault import Document, Vault

TODAY = date(2026, 12, 14)

def _vault():
    v = Vault()
    v.register(Document(id="passport", title="Passport", kind="passport",
                        expires="2027-03-01", ocr_text="P<UTOEXAMPLE"))
    v.register(Document(id="permit", title="Work permit", kind="permit",
                        expires="2026-12-20"))
    v.register(Document(id="insurance", title="Car insurance",
                        kind="insurance", expires="2026-12-01"))
    v.register(Document(id="deed", title="House deed", kind="legal"))
    return v

def test_alert_levels_and_order():
    alerts = _vault().alerts(TODAY)
    assert [a["document_id"] for a in alerts] == ["insurance", "permit",
                                                  "passport"]
    assert [a["level"] for a in alerts] == ["expired", "critical", "notice"]
    assert all(a["needs_approval"] and a["bucket"] == "papers"
               for a in alerts)

def test_no_expiry_no_alert():
    assert _vault().get("deed").alert_level(TODAY) is None

def test_far_expiry_no_alert():
    d = Document(id="x", title="X", expires="2028-01-01")
    assert d.alert_level(TODAY) is None and d.days_left(TODAY) > 90

def test_window_boundaries():
    for days, level in ((7, "critical"), (30, "warning"), (90, "notice")):
        from datetime import timedelta
        d = Document(id="x", title="X",
                     expires=(TODAY + timedelta(days=days)).isoformat())
        assert d.alert_level(TODAY) == level, days

def test_register_rejects_duplicate_and_bad_date():
    v = _vault()
    for doc in (Document(id="passport", title="Again"),
                Document(id="new", title="Bad", expires="01/03/2027")):
        try:
            v.register(doc); assert False, doc
        except ValueError:
            pass

def test_search_ocr_text():
    assert [d.id for d in _vault().search("utoexample")] == ["passport"]

def test_json_round_trip_and_empty_summary():
    v = Vault.from_json(_vault().to_json())
    assert len(v.documents) == 4
    assert Vault().summary(TODAY)["state"] == "empty"

if __name__ == "__main__":
    for n in sorted(dir()):
        if n.startswith("test_"):
            globals()[n](); print(n, "PASS")
