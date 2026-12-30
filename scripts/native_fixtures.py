"""Runs the original `deduplicate_punches` of this repo and writes fixtures/deduplicate_punches.json.

The Rust core in rust/deduplicate_punches must give the same answer for every case.
"""

import dataclasses
import enum
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from datetime import datetime

from kiosk_sync.reconciler import PunchEvent, deduplicate_punches  # noqa: E402


def _ev(
    event_id,
    employee_id,
    kind,
    recorded_at,
    received_at=None,
    terminal_id="k1",
    site_id="s1",
    source="biometric",
    lat=None,
    lon=None,
):
    return {
        "event_id": event_id,
        "employee_id": employee_id,
        "terminal_id": terminal_id,
        "site_id": site_id,
        "kind": kind,
        "recorded_at": recorded_at,
        "received_at": received_at or recorded_at,
        "source": source,
        "lat": lat,
        "lon": lon,
    }


# Each case: ("short_name", [first argument, second argument, ...]).
CASES = [
    (
        "single_punch",
        [[_ev("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00", "2026-12-01 08:01:00+00:00")], 90],
    ),
    (
        "out_of_order_replay",
        [
            [
                _ev("e3", "emp-2", "in", "2026-12-01 09:00:00+00:00"),
                _ev("e2", "emp-1", "out", "2026-12-01 17:00:00+00:00"),
                _ev("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
            ],
            90,
        ],
    ),
    (
        "double_tap_bounce_collapsed",
        [
            [
                _ev("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00", source="kiosk"),
                _ev("e2", "emp-1", "in", "2026-12-01 08:00:45+00:00", source="kiosk"),
            ],
            90,
        ],
    ),
    (
        "alternating_in_out_within_window",
        [
            [
                _ev("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
                _ev("e2", "emp-1", "out", "2026-12-01 08:00:30+00:00"),
            ],
            90,
        ],
    ),
    (
        "mixed_tz_offset_same_instant_order",
        [
            [
                _ev("e1", "emp-1", "in", "2026-12-01 13:30:00+05:30"),
                _ev("e2", "emp-1", "in", "2026-12-01 08:01:00+00:00"),
            ],
            90,
        ],
    ),
    (
        "custom_bounce_window_60s",
        [
            [
                _ev("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00", source="mobile", lat=-36.85, lon=174.76),
                _ev("e2", "emp-1", "in", "2026-12-01 08:01:15+00:00", source="mobile", lat=-36.85, lon=174.76),
            ],
            60,
        ],
    ),
    ("empty_events", [[], 90]),
    (
        "zero_bounce_window",
        [
            [
                _ev("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
                _ev("e2", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
                _ev("e3", "emp-1", "in", "2026-12-01 08:00:01+00:00"),
            ],
            0,
        ],
    ),
    (
        "limit_exact_boundary_90s",
        [
            [
                _ev("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
                _ev("e2", "emp-1", "in", "2026-12-01 08:01:30+00:00"),
                _ev("e3", "emp-1", "in", "2026-12-01 08:01:31+00:00"),
            ],
            90,
        ],
    ),
    (
        "limit_fractional_microseconds",
        [
            [
                _ev("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
                _ev("e2", "emp-1", "in", "2026-12-01 08:01:30.000001+00:00"),
            ],
            90,
        ],
    ),
    (
        "negative_bounce_window",
        [
            [
                _ev("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
                _ev("e2", "emp-1", "in", "2026-12-01 08:00:10+00:00"),
            ],
            -10,
        ],
    ),
    (
        "unicode_employee_and_event_ids",
        [
            [
                _ev("evt-田中", "田中", "in", "2026-12-01 08:00:00+00:00"),
                _ev("evt-é1", "Émilie", "in", "2026-12-01 08:00:00+00:00"),
                _ev("evt-é1", "Émilie", "in", "2026-12-01 09:00:00+00:00"),
                _ev("evt-ā1", "Āwhina", "in", "2026-12-01 08:00:00+00:00"),
            ],
            90,
        ],
    ),
    (
        "duplicate_event_ids_different_times",
        [
            [
                _ev("dup-1", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
                _ev("dup-1", "emp-1", "in", "2026-12-01 10:00:00+00:00"),
                _ev("ok-2", "emp-1", "out", "2026-12-01 17:00:00+00:00"),
            ],
            90,
        ],
    ),
    (
        "invalid_mixed_naive_and_aware_tz",
        [
            [
                _ev("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
                _ev("e2", "emp-1", "in", "2026-12-01 08:05:00"),
            ],
            90,
        ],
    ),
]


def call(args):
    """Calls the original function with the arguments of one case."""
    raw_events, bounce_window_s = args
    events = [
        PunchEvent(
            event_id=e["event_id"],
            employee_id=e["employee_id"],
            terminal_id=e["terminal_id"],
            site_id=e["site_id"],
            kind=e["kind"],
            recorded_at=datetime.fromisoformat(e["recorded_at"]),
            received_at=datetime.fromisoformat(e["received_at"]),
            source=e["source"],
            lat=e.get("lat"),
            lon=e.get("lon"),
        )
        for e in raw_events
    ]
    return deduplicate_punches(events, bounce_window_s)


def plain(value):
    """Turns a result into plain JSON data."""
    if dataclasses.is_dataclass(value):
        return plain(dataclasses.asdict(value))
    if isinstance(value, enum.Enum):
        return plain(value.value)
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(plain(v) for v in value)
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def main():
    cases = []
    for name, args in CASES:
        case = {"name": name, "args": plain(args)}
        try:
            case["expected"] = plain(call(args))
        except Exception as error:
            case["error"] = type(error).__name__
        cases.append(case)
    data = {"unit": "deduplicate_punches", "source": "src/kiosk_sync/reconciler.py:deduplicate_punches", "cases": cases}
    out = ROOT / "fixtures" / "deduplicate_punches.json"
    out.parent.mkdir(exist_ok=True)
    text = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)
    out.write_text(text + "\n", encoding="utf-8")
    print(f"{len(cases)} cases written to fixtures/deduplicate_punches.json")


if __name__ == "__main__":
    main()
