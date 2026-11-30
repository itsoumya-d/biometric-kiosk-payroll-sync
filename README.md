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

*Not legal or tax advice - check the official source.* Canonical regulatory URLs and timestamps are locked in `sources.lock.json`.

### Not Covered Yet

- Collective bargaining agreements (Kollektivverträge - KV) specific to retail, metalworking, or IT sectors.
- Night shift surcharges and Sunday/public holiday premium wage rules.
- Special rest rules for pregnant employees and apprentices under the Austrian KJBG.

## Running Tests

```bash
PYTHONPATH=src python3 -m pytest -v
```
