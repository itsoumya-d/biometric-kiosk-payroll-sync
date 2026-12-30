//! Sorts offline replayed punches and collapses duplicate or bounce events. The Rust version of `deduplicate_punches` in `src/kiosk_sync/reconciler.py`.
#![forbid(unsafe_code)]

use std::collections::HashSet;
use std::error::Error;
use std::fmt;

/// One biometric, kiosk, or mobile attendance punch event.
#[derive(Debug, Clone, PartialEq)]
pub struct PunchEvent {
    /// Unique identifier for the punch event.
    pub event_id: String,
    /// Identifier of the employee who clocked in or out.
    pub employee_id: String,
    /// Identifier of the terminal or device that captured the punch.
    pub terminal_id: String,
    /// Identifier of the site where the punch occurred.
    pub site_id: String,
    /// Punch direction, typically `"in"` or `"out"`.
    pub kind: String,
    /// ISO-8601 timestamp when the punch was recorded.
    pub recorded_at: String,
    /// ISO-8601 timestamp when the punch was received.
    pub received_at: String,
    /// Capture source such as `"biometric"`, `"kiosk"`, or `"mobile"`.
    pub source: String,
    /// Optional latitude for mobile punches.
    pub lat: Option<f64>,
    /// Optional longitude for mobile punches.
    pub lon: Option<f64>,
}

/// Kept punch events and dropped event identifiers after deduplication.
#[derive(Debug, Clone, PartialEq)]
pub struct DeduplicateResult {
    /// Retained events ordered by `(employee_id, recorded_at, event_id)`.
    pub kept: Vec<PunchEvent>,
    /// Identifiers of duplicate or bounce events that were dropped.
    pub dropped_ids: Vec<String>,
}

/// Refusal reasons returned by [`deduplicate_punches`].
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum DeduplicateError {
    /// A timestamp string could not be parsed as an ISO-8601 date-time.
    InvalidTimestamp(String),
    /// Events mixed timezone-aware and timezone-naive timestamps.
    MixedTimezone,
    /// Integer arithmetic overflowed `i64`.
    Overflow,
}

impl fmt::Display for DeduplicateError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidTimestamp(s) => write!(f, "invalid timestamp: {s}"),
            Self::MixedTimezone => {
                write!(f, "cannot compare offset-naive and offset-aware datetimes")
            }
            Self::Overflow => write!(f, "integer overflow"),
        }
    }
}

impl Error for DeduplicateError {}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct ParsedTime {
    epoch_us: i64,
    aware: bool,
}

fn is_leap(year: i64) -> bool {
    (year % 4 == 0 && year % 100 != 0) || year % 400 == 0
}

fn days_in_month(year: i64, month: i64) -> Option<i64> {
    let d = match month {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => {
            if is_leap(year) {
                29
            } else {
                28
            }
        }
        _ => return None,
    };
    Some(d)
}

fn days_from_civil(year: i64, month: i64, day: i64) -> Option<i64> {
    let y = if month <= 2 {
        year.checked_sub(1)?
    } else {
        year
    };
    let era = y.div_euclid(400);
    let yoe = y.checked_sub(era.checked_mul(400)?)?;
    let mp = if month > 2 {
        month.checked_sub(3)?
    } else {
        month.checked_add(9)?
    };
    let doy = mp
        .checked_mul(153)?
        .checked_add(2)?
        .div_euclid(5)
        .checked_add(day)?
        .checked_sub(1)?;
    let doe = yoe
        .checked_mul(365)?
        .checked_add(yoe.div_euclid(4))?
        .checked_sub(yoe.div_euclid(100))?
        .checked_add(doy)?;
    era.checked_mul(146_097)?
        .checked_add(doe)?
        .checked_sub(719_468)
}

fn parse_uint(s: &str, err_src: &str) -> Result<i64, DeduplicateError> {
    if s.is_empty() || !s.bytes().all(|b| b.is_ascii_digit()) {
        return Err(DeduplicateError::InvalidTimestamp(err_src.to_string()));
    }
    s.parse::<i64>()
        .map_err(|_| DeduplicateError::InvalidTimestamp(err_src.to_string()))
}

fn parse_iso_timestamp(raw: &str) -> Result<ParsedTime, DeduplicateError> {
    if raw.len() < 19 {
        return Err(DeduplicateError::InvalidTimestamp(raw.to_string()));
    }
    let bytes = raw.as_bytes();
    if bytes.get(4) != Some(&b'-')
        || bytes.get(7) != Some(&b'-')
        || !matches!(bytes.get(10), Some(b' ' | b'T' | b't'))
        || bytes.get(13) != Some(&b':')
        || bytes.get(16) != Some(&b':')
    {
        return Err(DeduplicateError::InvalidTimestamp(raw.to_string()));
    }

    let year = parse_uint(&raw[0..4], raw)?;
    let month = parse_uint(&raw[5..7], raw)?;
    let day = parse_uint(&raw[8..10], raw)?;
    let hour = parse_uint(&raw[11..13], raw)?;
    let minute = parse_uint(&raw[14..16], raw)?;
    let second = parse_uint(&raw[17..19], raw)?;

    let max_day = days_in_month(year, month)
        .ok_or_else(|| DeduplicateError::InvalidTimestamp(raw.to_string()))?;
    if day < 1 || day > max_day || hour > 23 || minute > 59 || second > 59 {
        return Err(DeduplicateError::InvalidTimestamp(raw.to_string()));
    }

    let mut rest = &raw[19..];
    let mut micros: i64 = 0;
    if let Some(after_dot) = rest.strip_prefix('.') {
        let frac_len = after_dot.bytes().take_while(|b| b.is_ascii_digit()).count();
        if frac_len == 0 || frac_len > 6 {
            return Err(DeduplicateError::InvalidTimestamp(raw.to_string()));
        }
        let mut scale = 1_000_000_i64;
        for b in after_dot.bytes().take(frac_len) {
            scale /= 10;
            let digit = i64::from(b - b'0');
            micros = micros
                .checked_add(digit.checked_mul(scale).ok_or(DeduplicateError::Overflow)?)
                .ok_or(DeduplicateError::Overflow)?;
        }
        rest = &after_dot[frac_len..];
    }

    let (aware, offset_s) = if rest.is_empty() {
        (false, 0_i64)
    } else if rest == "Z" || rest == "z" {
        (true, 0_i64)
    } else {
        let sign = match rest.as_bytes().first() {
            Some(b'+') => 1_i64,
            Some(b'-') => -1_i64,
            _ => return Err(DeduplicateError::InvalidTimestamp(raw.to_string())),
        };
        let tz = &rest[1..];
        let (off_h, off_m) = if tz.len() == 5 && tz.as_bytes().get(2) == Some(&b':') {
            (parse_uint(&tz[0..2], raw)?, parse_uint(&tz[3..5], raw)?)
        } else if tz.len() == 4 {
            (parse_uint(&tz[0..2], raw)?, parse_uint(&tz[2..4], raw)?)
        } else {
            return Err(DeduplicateError::InvalidTimestamp(raw.to_string()));
        };
        if off_h > 23 || off_m > 59 {
            return Err(DeduplicateError::InvalidTimestamp(raw.to_string()));
        }
        let secs = off_h
            .checked_mul(3_600)
            .and_then(|v| v.checked_add(off_m.checked_mul(60)?))
            .and_then(|v| v.checked_mul(sign))
            .ok_or(DeduplicateError::Overflow)?;
        (true, secs)
    };

    let days = days_from_civil(year, month, day).ok_or(DeduplicateError::Overflow)?;
    let local_s = days
        .checked_mul(86_400)
        .and_then(|v| v.checked_add(hour.checked_mul(3_600)?))
        .and_then(|v| v.checked_add(minute.checked_mul(60)?))
        .and_then(|v| v.checked_add(second))
        .ok_or(DeduplicateError::Overflow)?;
    let utc_s = local_s
        .checked_sub(offset_s)
        .ok_or(DeduplicateError::Overflow)?;
    let epoch_us = utc_s
        .checked_mul(1_000_000)
        .and_then(|v| v.checked_add(micros))
        .ok_or(DeduplicateError::Overflow)?;

    Ok(ParsedTime { epoch_us, aware })
}

/// Sorts replayed punch events by `(employee_id, recorded_at, event_id)` and drops duplicate IDs or same-kind bounce punches within `bounce_window_s` seconds.
pub fn deduplicate_punches(
    events: &[PunchEvent],
    bounce_window_s: i64,
) -> Result<DeduplicateResult, DeduplicateError> {
    let window_us = bounce_window_s
        .checked_mul(1_000_000)
        .ok_or(DeduplicateError::Overflow)?;

    let mut ordered: Vec<(i64, &PunchEvent)> = Vec::with_capacity(events.len());
    let mut tz_mode: Option<bool> = None;

    for ev in events {
        let parsed = parse_iso_timestamp(&ev.recorded_at)?;
        match tz_mode {
            None => tz_mode = Some(parsed.aware),
            Some(mode) if mode != parsed.aware => return Err(DeduplicateError::MixedTimezone),
            Some(_) => {}
        }
        ordered.push((parsed.epoch_us, ev));
    }

    ordered.sort_by(|(ts_a, a), (ts_b, b)| {
        a.employee_id
            .cmp(&b.employee_id)
            .then_with(|| ts_a.cmp(ts_b))
            .then_with(|| a.event_id.cmp(&b.event_id))
    });

    let mut kept: Vec<PunchEvent> = Vec::new();
    let mut kept_ts: Vec<i64> = Vec::new();
    let mut dropped_ids: Vec<String> = Vec::new();
    let mut seen_ids: HashSet<&str> = HashSet::new();

    for (ev_ts, ev) in ordered {
        if seen_ids.contains(ev.event_id.as_str()) {
            dropped_ids.push(ev.event_id.clone());
            continue;
        }
        seen_ids.insert(ev.event_id.as_str());

        if let (Some(prev), Some(&prev_ts)) = (kept.last(), kept_ts.last()) {
            if prev.employee_id == ev.employee_id && prev.kind == ev.kind {
                let delta_us = ev_ts
                    .checked_sub(prev_ts)
                    .ok_or(DeduplicateError::Overflow)?;
                if delta_us >= 0 && delta_us <= window_us {
                    dropped_ids.push(ev.event_id.clone());
                    continue;
                }
            }
        }

        kept.push(ev.clone());
        kept_ts.push(ev_ts);
    }

    Ok(DeduplicateResult { kept, dropped_ids })
}
