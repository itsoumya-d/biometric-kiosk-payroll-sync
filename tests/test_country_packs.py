from datetime import datetime, timezone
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
