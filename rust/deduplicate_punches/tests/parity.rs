//! Parity: the crate must agree with the original `deduplicate_punches` on every case of `fixtures/deduplicate_punches.json`.
use serde_json::Value;

/// One case. `args` holds the arguments of the original function, in order.
/// An input that the crate refuses must give `Err`.
fn run_case(args: &[Value]) -> Result<Value, String> {
    let raw_events = args[0].as_array().ok_or("events")?;
    let bounce_window_s = args[1].as_i64().ok_or("bounce_window_s")?;
    let mut events = Vec::with_capacity(raw_events.len());
    for e in raw_events {
        events.push(deduplicate_punches::PunchEvent {
            event_id: e["event_id"].as_str().ok_or("event_id")?.to_string(),
            employee_id: e["employee_id"].as_str().ok_or("employee_id")?.to_string(),
            terminal_id: e["terminal_id"].as_str().ok_or("terminal_id")?.to_string(),
            site_id: e["site_id"].as_str().ok_or("site_id")?.to_string(),
            kind: e["kind"].as_str().ok_or("kind")?.to_string(),
            recorded_at: e["recorded_at"].as_str().ok_or("recorded_at")?.to_string(),
            received_at: e["received_at"].as_str().ok_or("received_at")?.to_string(),
            source: e["source"].as_str().ok_or("source")?.to_string(),
            lat: e["lat"].as_f64(),
            lon: e["lon"].as_f64(),
        });
    }
    let answer = deduplicate_punches::deduplicate_punches(&events, bounce_window_s)
        .map_err(|e| e.to_string())?;
    let kept: Vec<Value> = answer
        .kept
        .into_iter()
        .map(|e| {
            serde_json::json!({
                "event_id": e.event_id,
                "employee_id": e.employee_id,
                "terminal_id": e.terminal_id,
                "site_id": e.site_id,
                "kind": e.kind,
                "recorded_at": e.recorded_at,
                "received_at": e.received_at,
                "source": e.source,
                "lat": e.lat,
                "lon": e.lon,
            })
        })
        .collect();
    Ok(serde_json::json!([kept, answer.dropped_ids]))
}

fn same(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::Number(x), Value::Number(y)) if x.is_f64() || y.is_f64() => {
            match (x.as_f64(), y.as_f64()) {
                (Some(x), Some(y)) => (x - y).abs() <= 1e-9 * x.abs().max(y.abs()).max(1.0),
                _ => false,
            }
        }
        (Value::Array(x), Value::Array(y)) => {
            x.len() == y.len() && x.iter().zip(y).all(|(x, y)| same(x, y))
        }
        (Value::Object(x), Value::Object(y)) => {
            x.len() == y.len() && x.iter().all(|(k, v)| y.get(k).is_some_and(|w| same(v, w)))
        }
        _ => a == b,
    }
}

#[test]
fn parity_with_the_original_on_every_case() {
    let path = concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../fixtures/deduplicate_punches.json"
    );
    let text = std::fs::read_to_string(path).expect("the fixtures file");
    let data: Value = serde_json::from_str(&text).expect("valid JSON");
    let cases = data["cases"].as_array().expect("a list of cases");
    assert!(cases.len() >= 10, "only {} cases", cases.len());
    for case in cases {
        let args = case["args"].as_array().expect("a list of arguments");
        match (run_case(args), case.get("expected")) {
            (Ok(got), Some(want)) => {
                assert!(same(&got, want), "{}: got {got}, want {want}", case["name"])
            }
            (Err(_), None) => {}
            (got, want) => panic!("{}: got {got:?}, want {want:?}", case["name"]),
        }
    }
}
