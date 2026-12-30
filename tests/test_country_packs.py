from datetime import datetime, timezone
import json
from pathlib import Path
import pytest

from kiosk_sync.reconciler import PunchEvent, SiteConfig, reconcile_shifts
from kiosk_sync.rules import CountryRulePack, load_country_pack

UTC = timezone.utc


def _dt(hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, 11, 24, hour, minute, second, tzinfo=UTC)


def test_unknown_country_raises_clear_error():
    with pytest.raises(ValueError, match="unsupported country pack: 'xx'"):
        load_country_pack("xx")


def test_load_country_pack_nz():
    pack = load_country_pack("nz")
    assert isinstance(pack, CountryRulePack)
    assert pack.country_code == "nz"
    assert pack.ordinary_daily_hours == 8.0
    assert pack.unpaid_break_threshold_h == 5.0
    assert pack.unpaid_break_min == 30
    assert pack.rounding_increment_min == 15
    assert len(pack.rules) >= 3


def test_load_country_pack_at():
    pack = load_country_pack("at")
    assert isinstance(pack, CountryRulePack)
    assert pack.country_code == "at"
    assert pack.ordinary_daily_hours == 8.0
    assert pack.unpaid_break_threshold_h == 6.0
    assert pack.unpaid_break_min == 30
    assert pack.max_daily_working_hours == 12.0
    assert len(pack.rules) >= 3


def test_nz_regression_unchanged():
    # In New Zealand, meal break applies when working > 5.0 hours
    # Source: https://www.employment.govt.nz/hours-and-wages/breaks/rest-and-meal-breaks
    sites = {"site-nz": SiteConfig("site-nz", -36.85, 174.76, radius_m=200.0)}
    events = [
        PunchEvent("p1", "emp-nz", "k1", "site-nz", "in", _dt(8, 0), _dt(8, 0), "kiosk"),
        PunchEvent("p2", "emp-nz", "k1", "site-nz", "out", _dt(13, 30), _dt(13, 30), "kiosk"),
    ]
    # 5.5 hours elapsed -> 30 min break deducted -> 5.0 hours net
    lines, dropped = reconcile_shifts(events, sites, country="nz")
    assert dropped == []
    assert len(lines) == 1
    assert lines[0].break_deducted_min == 30
    assert lines[0].regular_hours == 5.0
    assert lines[0].overtime_hours == 0.0


def test_at_break_applied_only_after_6_hours():
    # In Austria (§ 11 AZG), rest break is granted only if daily work exceeds 6 hours.
    # A 5.5 hour shift does NOT trigger mandatory meal break deduction.
    # Source: https://www.arbeiterkammer.at/arbeitszeit (§ 11 AZG)
    sites = {"vienna-hub": SiteConfig("vienna-hub", 48.208, 16.373, radius_m=200.0)}
    events = [
        PunchEvent("p1", "emp-at1", "k1", "vienna-hub", "in", _dt(8, 0), _dt(8, 0), "kiosk"),
        PunchEvent("p2", "emp-at1", "k1", "vienna-hub", "out", _dt(13, 30), _dt(13, 30), "kiosk"),
    ]
    lines, dropped = reconcile_shifts(events, sites, country="at")
    assert dropped == []
    assert len(lines) == 1
    assert lines[0].break_deducted_min == 0
    assert lines[0].regular_hours == 5.5
    assert lines[0].overtime_hours == 0.0


def test_at_break_applied_when_exceeding_6_hours():
    # In Austria (§ 11 AZG), working 7.0 hours triggers 30-min break deduction.
    # Net: 7.0h - 0.5h = 6.5h regular hours.
    # Source: https://www.ris.bka.gv.at/GeltendeFassung.wxe?Abfrage=Bundesnormen&Gesetzesnummer=10008238
    sites = {"vienna-hub": SiteConfig("vienna-hub", 48.208, 16.373, radius_m=200.0)}
    events = [
        PunchEvent("p1", "emp-at2", "k1", "vienna-hub", "in", _dt(8, 0), _dt(8, 0), "kiosk"),
        PunchEvent("p2", "emp-at2", "k1", "vienna-hub", "out", _dt(15, 0), _dt(15, 0), "kiosk"),
    ]
    lines, dropped = reconcile_shifts(events, sites, country="at")
    assert dropped == []
    assert len(lines) == 1
    assert lines[0].break_deducted_min == 30
    assert lines[0].regular_hours == 6.5
    assert lines[0].overtime_hours == 0.0


def test_at_daily_hours_exceeding_12h_flags_anomaly():
    # In Austria (§ 9 AZG), statutory maximum working time is 12 hours per day.
    # Working 14.0h raw - 0.5h break = 13.5h net flags azg_max_hours_breach.
    # Source: https://www.ris.bka.gv.at/GeltendeFassung.wxe?Abfrage=Bundesnormen&Gesetzesnummer=10008238 § 9 AZG
    sites = {"vienna-hub": SiteConfig("vienna-hub", 48.208, 16.373, radius_m=200.0)}
    events = [
        PunchEvent("p1", "emp-at3", "k1", "vienna-hub", "in", _dt(6, 0), _dt(6, 0), "kiosk"),
        PunchEvent("p2", "emp-at3", "k1", "vienna-hub", "out", _dt(20, 0), _dt(20, 0), "kiosk"),
    ]
    lines, dropped = reconcile_shifts(events, sites, country="at")
    assert dropped == []
    assert len(lines) == 1
    assert lines[0].break_deducted_min == 30
    assert lines[0].regular_hours == 8.0
    assert lines[0].overtime_hours == 5.5
    assert "azg_max_hours_breach:13.5h" in lines[0].anomalies


def test_load_country_pack_in():
    # Official sources:
    # - https://www.labour.gov.in/static/uploads/2026/05/6eb0c35ba63b776487a025e5123b6b12.pdf (Rule 5(1): 8h normal day)
    # - https://www.labour.gov.in/static/uploads/2025/06/b878b8d9f3d9abc62fbe0a6c92f606e3.pdf (Factories Act §§ 54-56)
    pack = load_country_pack("in")
    assert isinstance(pack, CountryRulePack)
    assert pack.country_code == "in"
    assert pack.ordinary_daily_hours == 8.0
    assert pack.unpaid_break_threshold_h == 5.0
    assert pack.unpaid_break_min == 30
    assert pack.max_daily_working_hours == 9.0
    assert pack.max_spreadover_hours == 10.5
    assert len(pack.rules) >= 4


def test_in_rest_interval_and_normal_day_boundaries():
    # India: 5h continuous cap before mandatory >= 30m rest interval (Factories Act 1948, § 55(1));
    # normal working day = 8h before overtime (Code on Wages Central Rules, Rule 5(1)).
    # Sources:
    # - https://www.labour.gov.in/static/uploads/2025/06/b878b8d9f3d9abc62fbe0a6c92f606e3.pdf (§ 55(1))
    # - https://www.labour.gov.in/static/uploads/2026/05/6eb0c35ba63b776487a025e5123b6b12.pdf (Rule 5(1))
    sites = {"blr-hub": SiteConfig("blr-hub", 12.9716, 77.5946, radius_m=200.0)}

    # Case A: exactly 5.0h continuous work does not exceed 5h -> 0 break deducted, 5.0h regular
    ev_5h = [
        PunchEvent("p1", "emp-in1", "k1", "blr-hub", "in", _dt(9, 0), _dt(9, 0), "kiosk"),
        PunchEvent("p2", "emp-in1", "k1", "blr-hub", "out", _dt(14, 0), _dt(14, 0), "kiosk"),
    ]
    lines_a, dropped_a = reconcile_shifts(ev_5h, sites, country="in")
    assert dropped_a == []
    assert lines_a[0].break_deducted_min == 0
    assert lines_a[0].regular_hours == 5.0
    assert lines_a[0].overtime_hours == 0.0
    assert lines_a[0].anomalies == ()

    # Case B: 9.0h raw elapsed (> 5h -> 30m rest deducted = 8.5h net -> 8.0h regular + 0.5h overtime, within 9h § 54 limit)
    ev_9h = [
        PunchEvent("p3", "emp-in2", "k1", "blr-hub", "in", _dt(9, 0), _dt(9, 0), "kiosk"),
        PunchEvent("p4", "emp-in2", "k1", "blr-hub", "out", _dt(18, 0), _dt(18, 0), "kiosk"),
    ]
    lines_b, dropped_b = reconcile_shifts(ev_9h, sites, country="in")
    assert dropped_b == []
    assert lines_b[0].break_deducted_min == 30
    assert lines_b[0].regular_hours == 8.0
    assert lines_b[0].overtime_hours == 0.5
    assert lines_b[0].anomalies == ()


def test_in_daily_max_hours_exceeding_9h_flags_anomaly():
    # Under § 54 of The Factories Act, 1948, no adult worker shall work more than 9 hours in any day.
    # 10.0h raw - 0.5h rest = 9.5h net exceeds 9.0h max without exceeding 10.5h spread-over.
    # Source: https://www.labour.gov.in/static/uploads/2025/06/b878b8d9f3d9abc62fbe0a6c92f606e3.pdf (§ 54)
    sites = {"blr-hub": SiteConfig("blr-hub", 12.9716, 77.5946, radius_m=200.0)}
    events = [
        PunchEvent("p1", "emp-in3", "k1", "blr-hub", "in", _dt(8, 0), _dt(8, 0), "kiosk"),
        PunchEvent("p2", "emp-in3", "k1", "blr-hub", "out", _dt(18, 0), _dt(18, 0), "kiosk"),
    ]
    lines, dropped = reconcile_shifts(events, sites, country="in")
    assert dropped == []
    assert len(lines) == 1
    assert lines[0].break_deducted_min == 30
    assert lines[0].regular_hours == 8.0
    assert lines[0].overtime_hours == 1.5
    assert "in_max_hours_breach:9.5h" in lines[0].anomalies
    assert not any(a.startswith("in_spreadover_breach:") for a in lines[0].anomalies)


def test_in_spreadover_exceeding_10_5h_flags_anomaly():
    # Under § 56 of The Factories Act, 1948, total periods of work inclusive of rest intervals
    # must not spread over more than 10.5 hours in any day.
    # Source: https://www.labour.gov.in/static/uploads/2025/06/b878b8d9f3d9abc62fbe0a6c92f606e3.pdf (§ 56)
    sites = {"blr-hub": SiteConfig("blr-hub", 12.9716, 77.5946, radius_m=200.0)}
    events = [
        PunchEvent("p1", "emp-in4", "k1", "blr-hub", "in", _dt(7, 0), _dt(7, 0), "kiosk"),
        PunchEvent("p2", "emp-in4", "k1", "blr-hub", "out", _dt(18, 0), _dt(18, 0), "kiosk"),
    ]
    lines, dropped = reconcile_shifts(events, sites, country="in")
    assert dropped == []
    assert len(lines) == 1
    assert lines[0].break_deducted_min == 30
    assert lines[0].regular_hours == 8.0
    assert lines[0].overtime_hours == 2.5
    assert "in_max_hours_breach:10.5h" in lines[0].anomalies
    assert "in_spreadover_breach:11.0h" in lines[0].anomalies


def test_de_pack_loads_official_arbzg_rules():
    # Sources: https://www.gesetze-im-internet.de/arbzg/__3.html, __4.html, __5.html
    pack = load_country_pack("de")
    assert pack.country_code == "de"
    assert pack.ordinary_daily_hours == 8.0
    assert pack.unpaid_break_threshold_h == 6.0
    assert pack.unpaid_break_min == 30
    assert pack.max_daily_working_hours == 10.0
    assert {r.rule_id for r in pack.rules} == {
        "arbzg_normal_daily_hours",
        "arbzg_daily_max_hours_limit",
        "arbzg_mandatory_break_threshold",
        "arbzg_min_inter_shift_rest",
    }
    for r in pack.rules:
        assert r.source_url.startswith("https://www.gesetze-im-internet.de/arbzg/")
        assert r.checked_on == "2026-12-20"


def test_de_break_applies_only_above_6h():
    # Under § 4 ArbZG, a 30-minute break applies when working time exceeds 6 hours.
    # Source: https://www.gesetze-im-internet.de/arbzg/__4.html
    sites = {"dus-hub": SiteConfig("dus-hub", 51.2277, 6.7735, radius_m=200.0)}
    exact_6h = [
        PunchEvent("d1", "emp-de1", "k1", "dus-hub", "in", _dt(8, 0), _dt(8, 0), "kiosk"),
        PunchEvent("d2", "emp-de1", "k1", "dus-hub", "out", _dt(14, 0), _dt(14, 0), "kiosk"),
    ]
    lines_6h, dropped_6h = reconcile_shifts(exact_6h, sites, country="de")
    assert dropped_6h == []
    assert lines_6h[0].break_deducted_min == 0
    assert lines_6h[0].regular_hours == 6.0

    over_6h = [
        PunchEvent("d3", "emp-de2", "k1", "dus-hub", "in", _dt(8, 0), _dt(8, 0), "kiosk"),
        PunchEvent("d4", "emp-de2", "k1", "dus-hub", "out", _dt(14, 30), _dt(14, 30), "kiosk"),
    ]
    lines_65, dropped_65 = reconcile_shifts(over_6h, sites, country="de")
    assert dropped_65 == []
    assert lines_65[0].break_deducted_min == 30
    assert lines_65[0].regular_hours == 6.0


def test_de_max_daily_hours_10h_flags_breach():
    # Under § 3 ArbZG, daily working time may be extended up to at most 10 hours.
    # Source: https://www.gesetze-im-internet.de/arbzg/__3.html
    sites = {"dus-hub": SiteConfig("dus-hub", 51.2277, 6.7735, radius_m=200.0)}
    events = [
        PunchEvent("d5", "emp-de3", "k1", "dus-hub", "in", _dt(7, 0), _dt(7, 0), "kiosk"),
        PunchEvent("d6", "emp-de3", "k1", "dus-hub", "out", _dt(18, 0), _dt(18, 0), "kiosk"),
    ]
    lines, dropped = reconcile_shifts(events, sites, country="de")
    assert dropped == []
    assert lines[0].break_deducted_min == 30
    assert lines[0].regular_hours == 8.0
    assert lines[0].overtime_hours == 2.5
    assert "arbzg_max_hours_breach:10.5h" in lines[0].anomalies


def test_de_normal_shift_and_unknown_country_guard():
    # Under § 3 ArbZG, normal workday is 8 hours; unknown country raises explicit ValueError.
    # Source: https://www.gesetze-im-internet.de/arbzg/__3.html
    sites = {"dus-hub": SiteConfig("dus-hub", 51.2277, 6.7735, radius_m=200.0)}
    events = [
        PunchEvent("d7", "emp-de4", "k1", "dus-hub", "in", _dt(9, 0), _dt(9, 0), "kiosk"),
        PunchEvent("d8", "emp-de4", "k1", "dus-hub", "out", _dt(17, 30), _dt(17, 30), "kiosk"),
    ]
    lines, dropped = reconcile_shifts(events, sites, country="de")
    assert dropped == []
    assert lines[0].regular_hours == 8.0
    assert lines[0].overtime_hours == 0.0
    assert lines[0].anomalies == ()
    with pytest.raises(ValueError, match="unsupported country pack"):
        load_country_pack("zz")


def test_us_pack_loads_official_flsa_defaults():
    # Source: https://www.dol.gov/agencies/whd/flsa
    pack = load_country_pack("us")
    assert pack.country_code == "us"
    assert pack.ordinary_daily_hours == 8.0
    assert pack.unpaid_break_min == 0
    assert pack.rounding_increment_min == 15
    by_id = {r.rule_id: r for r in pack.rules}
    assert by_id["us_flsa_overtime_and_min_wage"].values["federal_minimum_wage_cents"] == 725
    assert by_id["us_flsa_overtime_and_min_wage"].values["weekly_overtime_threshold_h"] == 40.0
    assert by_id["us_flsa_overtime_and_min_wage"].values["overtime_multiplier"] == 1.5


def test_us_normal_shift_no_federal_break_deduction():
    # Federal FLSA does not require lunch or coffee breaks, so no automatic unpaid break is deducted.
    # Source: https://www.dol.gov/general/topic/workhours/breaks
    sites = {"sfo-hub": SiteConfig("sfo-hub", 37.7749, -122.4194, radius_m=200.0)}
    events = [
        PunchEvent("u1", "emp-us1", "k1", "sfo-hub", "in", _dt(9, 0), _dt(9, 0), "kiosk"),
        PunchEvent("u2", "emp-us1", "k1", "sfo-hub", "out", _dt(17, 0), _dt(17, 0), "kiosk"),
    ]
    lines, dropped = reconcile_shifts(events, sites, country="us")
    assert dropped == []
    assert lines[0].break_deducted_min == 0
    assert lines[0].regular_hours == 8.0
    assert lines[0].overtime_hours == 0.0
    assert lines[0].anomalies == ()


def test_us_quarter_hour_rounding_neutral_boundary():
    # 29 CFR § 785.48 permits 15-minute rounding: 8h07m rounds to 8.0h; 8h08m rounds to 8.25h.
    # Source: https://www.ecfr.gov/current/title-29/subtitle-B/chapter-V/subchapter-B/part-785/subpart-D/section-785.48
    sites = {"nyc-hub": SiteConfig("nyc-hub", 40.7128, -74.0060, radius_m=200.0)}
    down_events = [
        PunchEvent("u3", "emp-us2", "k1", "nyc-hub", "in", _dt(9, 0), _dt(9, 0), "kiosk"),
        PunchEvent("u4", "emp-us2", "k1", "nyc-hub", "out", _dt(17, 7), _dt(17, 7), "kiosk"),
    ]
    up_events = [
        PunchEvent("u5", "emp-us3", "k1", "nyc-hub", "in", _dt(9, 0), _dt(9, 0), "kiosk"),
        PunchEvent("u6", "emp-us3", "k1", "nyc-hub", "out", _dt(17, 8), _dt(17, 8), "kiosk"),
    ]
    down_lines, _ = reconcile_shifts(down_events, sites, country="us")
    up_lines, _ = reconcile_shifts(up_events, sites, country="us")
    assert down_lines[0].regular_hours == 8.0
    assert down_lines[0].overtime_hours == 0.0
    assert up_lines[0].regular_hours == 8.0
    assert up_lines[0].overtime_hours == 0.25


def test_us_sources_locked_and_unknown_country_refused():
    lock_path = Path(__file__).resolve().parent.parent / "sources.lock.json"
    locked = json.loads(lock_path.read_text(encoding="utf-8"))["sources"]
    pack = load_country_pack("us")
    for rule in pack.rules:
        assert rule.source_url in locked
        assert locked[rule.source_url]["country"] == "us"
    with pytest.raises(ValueError, match="unsupported country pack"):
        load_country_pack("us-unknown")



