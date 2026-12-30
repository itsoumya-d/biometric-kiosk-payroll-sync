# Biometric & Kiosk Attendance Payroll Sync

Offline-resilient clock-in event ingestion, geofenced mobile reconciliation, and idempotent payroll batch export engine for multi-site workforce platforms.

## Problem

Field teams, warehouses, and retail venues capture clock-in events from both tablet/biometric kiosks in patchy connectivity zones and GPS-enabled mobile apps. Without deterministic event handling, teams hit three recurring operational failures:

1. **Duplicate bounce punches** when staff tap a badge twice or a kiosk replays buffered offline events after reconnect.
2. **Unsynchronized terminal clocks & buddy-clocking** when mobile punches fall outside site geofences or kiosk NTP drift exceeds tolerance.
3. **Double-posted payroll exports** when re-running pay runs across Xero/iPayroll-style accounting targets.

## Supported Country Packs

Jurisdiction-specific working hour, overtime, and mandatory break thresholds are loaded declaratively from versioned country packs:

| Country | Code | Statute / Regulatory Basis | Break Threshold | Daily Max Limit | Rules As Of |
|:---|:---|:---|:---|:---|:---|
| New Zealand | `nz` | Employment Relations Act 2000 (Part 6D) | 30m break after > 5.0h | - | 2026-11-30 |
| Austria | `at` | Arbeitszeitgesetz (AZG - BGBl. Nr. 461/1969) | 30m break after > 6.0h (§ 11) | 12.0h (§ 9 AZG) | 2026-11-30 |
| India | `in` | Factories Act, 1948 (§§ 54-56) & Code on Wages Rules (Rule 5) | 30m break after > 5.0h (§ 55) | 9.0h / 10.5h spread-over | 2026-12-03 |
| Germany | `de` | Arbeitszeitgesetz (ArbZG §§ 3-5) | 30m break after > 6.0h (§ 4) | 10.0h (§ 3 ArbZG) | 2026-12-20 |
| United States | `us` | Fair Labor Standards Act (FLSA) & 29 CFR § 785.48 | None mandated federally (short 5–20m paid) | - | 2026-12-30 |

Rules as of 2026-12-30. *Not legal or tax advice - check the official source.* Canonical regulatory URLs and timestamps are locked in `sources.lock.json`.

### Not Covered Yet

- Collective bargaining agreements (Kollektivverträge - KV) specific to retail, metalworking, or IT sectors.
- Night shift surcharges and Sunday/public holiday premium wage rules.
- Special rest rules for pregnant employees and apprentices under the Austrian KJBG.
- India state-specific Shops & Establishments Acts variations, Chief Inspector written exemptions (6h continuous / 12h spread-over under §§ 55-56), 48h weekly ceilings, and 2x overtime wage calculations.
- Germany second-tier 45-minute break for shifts exceeding 9 hours (§ 4 ArbZG), 24-week / 6-month 8h averaging check (§ 3 ArbZG), and cross-shift 11-hour rest enforcement (§ 5 ArbZG).
- United States state-level minimum wages and meal/rest break mandates (e.g., California, New York), weekly 40-hour cumulative overtime rollup (the daily `8.0` benchmark applies per shift), exempt vs. non-exempt classification, and tipped-wage credits.

## Running Tests

```bash
PYTHONPATH=src python3 -m pytest -v
```

## Native core (Rust)

`rust/deduplicate_punches` is the Rust version of `deduplicate_punches` in `src/kiosk_sync/reconciler.py`. It sorts offline replayed punches by employee, instant, and event ID, then drops duplicate IDs and same-kind bounce taps inside the configured window.

Why native: It runs without a Python or Node runtime, rejects mixed naive/aware timestamps, and turns integer overflow into an explicit error.

Run its tests: `cd rust && cargo test --all`

Parity: the Rust code and the original give the same answer on all 14 cases of `fixtures/deduplicate_punches.json`, which `scripts/native_fixtures.py` writes by running the original.
