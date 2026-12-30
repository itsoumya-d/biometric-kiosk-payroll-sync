# Notes: deduplicate_punches

Sorts offline replayed attendance punches by employee, instant, and event ID, then drops duplicate IDs and same-kind bounce taps inside a configurable window.

## Design decisions

1. **Exact `i64` epoch microseconds with checked math**: Parsing ISO-8601 timestamps into UTC microseconds avoids floating-point rounding drift at exact boundaries like `90.000001s` and catches integer overflow via `checked_*` operations instead of panicking.
2. **Timezone consistency enforcement**: Tracking whether the first event carries an offset mirrors Python's `TypeError` when naive and offset-aware datetimes are mixed, returning `DeduplicateError::MixedTimezone`.
3. **Standard-library-only crate**: Zero runtime dependencies keep the crate portable and easy to audit while preserving Python's stable sort order via `slice::sort_by` and UTF-8 scalar comparison.

## Interviewer questions

1. Q: Why compare each event against the last kept event instead of the last seen event?
   A: Comparing against the last kept event matches the original Python implementation, so a burst of rapid duplicate taps still measures elapsed time from the accepted punch rather than sliding the window forward indefinitely.
2. Q: How does a negative `bounce_window_s` behave?
   A: The check `delta_us >= 0 && delta_us <= window_us` is always false when the window is negative, so duplicate `event_id`s are still removed while rapid same-kind punches are all retained.
3. Q: What happens if a kiosk mixes local naive timestamps with UTC timestamps in one batch?
   A: The function refuses the batch with `DeduplicateError::MixedTimezone` instead of silently guessing an offset, preventing corrupted payroll shift ordering.
