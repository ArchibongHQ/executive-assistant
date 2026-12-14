import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "src"))
from registers import Car, HouseItem, Policy, Registers

def _regs():
    return Registers(
        cars=[Car("Family car", service_due="2026-12-20",
                  insurance_due="2027-06-01", registration_due="2026-12-01")],
        house=[HouseItem("Boiler", "maintenance", "2027-01-10"),
               HouseItem("Electricity", "utility", "2026-11-15", interval_days=30),
               HouseItem("Fridge", "warranty", None)],
        policies=[Policy("Home insurance", "home", "2026-12-25",
                         owner_member_id="m0002")])

def test_coming_up_sorted_overdue_first_horizon_applied():
    ev = _regs().coming_up("2026-12-14", horizon_days=90)
    assert [(e.item, e.kind, e.days_left) for e in ev] == [
        ("Family car", "registration", -13),
        ("Electricity", "utility", 1),
        ("Family car", "service", 6),
        ("Home insurance", "home renewal", 11),
        ("Boiler", "maintenance", 27),
    ]
    days = [e.days_left for e in ev]
    assert days == sorted(days)
    assert ev[0].urgency == 100 and ev[0].days_left == -13
    assert all(e.days_left <= 90 for e in ev)
    assert not any(e.item == "Fridge" for e in ev)        # unknown date, skipped
    assert not any(e.kind == "insurance" for e in ev)      # beyond horizon

def test_recurring_utility_rolls_forward():
    ev = _regs().coming_up("2026-12-14", horizon_days=90)
    util = [e for e in ev if e.kind == "utility"][0]
    assert str(util.due) == "2026-12-15" and util.days_left == 1

def test_member_filter_keeps_unassigned():
    ev = _regs().coming_up("2026-12-14", horizon_days=90, member_id="m9999")
    assert not any(e.item == "Home insurance" for e in ev)
    ev2 = _regs().coming_up("2026-12-14", horizon_days=90, member_id="m0002")
    assert any(e.item == "Home insurance" for e in ev2)

def test_bad_date_and_kind_rejected():
    for fn in (lambda: Car("X", service_due="14/12/2026").events(__import__("datetime").date(2026,12,14)),
               lambda: HouseItem("X", "bogus", "2027-01-01").events(__import__("datetime").date(2026,12,14))):
        try:
            fn(); assert False
        except ValueError:
            pass
