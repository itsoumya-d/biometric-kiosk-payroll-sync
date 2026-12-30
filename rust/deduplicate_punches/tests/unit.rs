use deduplicate_punches::*;

fn punch(id: &str, emp: &str, kind: &str, recorded_at: &str) -> PunchEvent {
    PunchEvent {
        event_id: id.to_string(),
        employee_id: emp.to_string(),
        terminal_id: "k1".to_string(),
        site_id: "s1".to_string(),
        kind: kind.to_string(),
        recorded_at: recorded_at.to_string(),
        received_at: recorded_at.to_string(),
        source: "biometric".to_string(),
        lat: None,
        lon: None,
    }
}

#[test]
fn empty_input_returns_empty_lists() {
    let result = deduplicate_punches(&[], 90).unwrap();
    assert!(result.kept.is_empty());
    assert!(result.dropped_ids.is_empty());
}

#[test]
fn order_sorts_by_employee_then_timestamp_then_id() {
    let events = vec![
        punch("e3", "emp-2", "in", "2026-12-01 09:00:00+00:00"),
        punch("e2", "emp-1", "out", "2026-12-01 17:00:00+00:00"),
        punch("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
    ];
    let result = deduplicate_punches(&events, 90).unwrap();
    let kept_ids: Vec<&str> = result.kept.iter().map(|e| e.event_id.as_str()).collect();
    assert_eq!(kept_ids, vec!["e1", "e2", "e3"]);
    assert!(result.dropped_ids.is_empty());
}

#[test]
fn duplicate_id_and_bounce_are_dropped() {
    let events = vec![
        punch("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
        punch("e1", "emp-1", "in", "2026-12-01 10:00:00+00:00"),
        punch("e2", "emp-1", "in", "2026-12-01 08:00:45+00:00"),
        punch("e3", "emp-1", "out", "2026-12-01 08:01:00+00:00"),
    ];
    let result = deduplicate_punches(&events, 90).unwrap();
    let kept_ids: Vec<&str> = result.kept.iter().map(|e| e.event_id.as_str()).collect();
    assert_eq!(kept_ids, vec!["e1", "e3"]);
    assert_eq!(result.dropped_ids, vec!["e2", "e1"]);
}

#[test]
fn zero_bounce_window_drops_only_exact_same_instant() {
    let events = vec![
        punch("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
        punch("e2", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
        punch("e3", "emp-1", "in", "2026-12-01 08:00:01+00:00"),
    ];
    let result = deduplicate_punches(&events, 0).unwrap();
    let kept_ids: Vec<&str> = result.kept.iter().map(|e| e.event_id.as_str()).collect();
    assert_eq!(kept_ids, vec!["e1", "e3"]);
    assert_eq!(result.dropped_ids, vec!["e2"]);
}

#[test]
fn limit_boundary_handles_microseconds() {
    let events = vec![
        punch("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
        punch("e2", "emp-1", "in", "2026-12-01 08:01:30+00:00"),
        punch("e3", "emp-1", "in", "2026-12-01 08:01:30.000001+00:00"),
    ];
    let result = deduplicate_punches(&events, 90).unwrap();
    let kept_ids: Vec<&str> = result.kept.iter().map(|e| e.event_id.as_str()).collect();
    assert_eq!(kept_ids, vec!["e1", "e3"]);
    assert_eq!(result.dropped_ids, vec!["e2"]);
}

#[test]
fn negative_window_disables_bounce_collapse() {
    let events = vec![
        punch("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
        punch("e2", "emp-1", "in", "2026-12-01 08:00:05+00:00"),
    ];
    let result = deduplicate_punches(&events, -10).unwrap();
    assert_eq!(result.kept.len(), 2);
    assert!(result.dropped_ids.is_empty());
}

#[test]
fn unicode_employee_ids_sort_by_code_point() {
    let events = vec![
        punch("e-jp", "田中", "in", "2026-12-01 08:00:00+00:00"),
        punch("e-fr", "Émilie", "in", "2026-12-01 08:00:00+00:00"),
        punch("e-nz", "Āwhina", "in", "2026-12-01 08:00:00+00:00"),
    ];
    let result = deduplicate_punches(&events, 90).unwrap();
    let kept_emps: Vec<&str> = result.kept.iter().map(|e| e.employee_id.as_str()).collect();
    assert_eq!(kept_emps, vec!["Émilie", "Āwhina", "田中"]);
}

#[test]
fn invalid_mixed_timezone_returns_error() {
    let events = vec![
        punch("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00"),
        punch("e2", "emp-1", "in", "2026-12-01 08:05:00"),
    ];
    assert_eq!(
        deduplicate_punches(&events, 90),
        Err(DeduplicateError::MixedTimezone)
    );
}

#[test]
fn overflow_bounce_window_returns_error() {
    let events = vec![punch("e1", "emp-1", "in", "2026-12-01 08:00:00+00:00")];
    assert_eq!(
        deduplicate_punches(&events, i64::MAX),
        Err(DeduplicateError::Overflow)
    );
}
