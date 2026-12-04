// Development Command Center desktop shell (DCC-06, DECISIONS D23).
//
// The webview never sees the API token and has no network, shell or filesystem permissions. It reaches DCC
// only through three commands:
//   api_get(path)                         GET of a validated /v1/... path on the loopback API
//   api_subscribe(stream, project_id, after)   relays the SSE stream as "dcc-stream" window events, with
//                                          reconnect and resume after the last delivered seq
//   api_unsubscribe(stream)
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::collections::HashMap;
use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

use serde::{Deserialize, Serialize};
use tauri::{Emitter, State};

#[derive(Deserialize, Clone)]
struct Endpoint {
    url: String,
    token: String,
}

fn data_root() -> PathBuf {
    if let Ok(v) = std::env::var("DCC_DATA_ROOT") {
        return PathBuf::from(v);
    }
    PathBuf::from(std::env::var("USERPROFILE").unwrap_or_default()).join(".dcc")
}

fn endpoint() -> Result<Endpoint, String> {
    let p = data_root().join("api").join("endpoint.json");
    let text = std::fs::read_to_string(&p)
        .map_err(|_| "DCC API is not running (no endpoint file); start it with `dcc api serve`".to_string())?;
    let ep: Endpoint = serde_json::from_str(&text).map_err(|e| format!("invalid endpoint file: {e}"))?;
    if !ep.url.starts_with("http://127.0.0.1:") {
        return Err("endpoint is not a loopback address; refusing".into());
    }
    Ok(ep)
}

fn valid_path(path: &str) -> bool {
    path.starts_with("/v1/")
        && path.len() < 512
        && !path.contains("..")
        && !path.contains("//")
        && path.chars().all(|c| c.is_ascii_alphanumeric() || "/?=&-_.%".contains(c))
}

fn valid_project(id: &str) -> bool {
    let b = id.as_bytes();
    (2..=40).contains(&b.len())
        && b[0].is_ascii_alphanumeric()
        && b.iter().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || *c == b'-')
}

#[tauri::command]
fn api_get(path: String) -> Result<String, String> {
    if !valid_path(&path) || path.contains("/stream") {
        return Err("path not allowed".into());
    }
    let ep = endpoint()?;
    let resp = ureq::get(&format!("{}{}", ep.url, path))
        .set("Authorization", &format!("Bearer {}", ep.token))
        .timeout(Duration::from_secs(15))
        .call();
    match resp {
        Ok(r) => r.into_string().map_err(|e| e.to_string()),
        Err(ureq::Error::Status(code, r)) => Err(format!("HTTP {code}: {}", r.into_string().unwrap_or_default())),
        Err(e) => Err(format!("API unreachable: {e}")),
    }
}

#[derive(Default)]
struct Streams(Mutex<HashMap<String, Arc<AtomicBool>>>);

#[derive(Serialize, Clone)]
struct StreamMsg {
    stream: String,
    kind: &'static str,
    data: Option<String>,
    detail: Option<String>,
}

fn send(app: &tauri::AppHandle, stream: &str, kind: &'static str, data: Option<String>, detail: Option<String>) {
    let _ = app.emit("dcc-stream", StreamMsg { stream: stream.to_string(), kind, data, detail });
}

#[tauri::command]
fn api_subscribe(app: tauri::AppHandle, streams: State<Streams>, stream: String, project_id: String,
                 after: u64) -> Result<(), String> {
    if !valid_project(&project_id) || stream.len() > 128 {
        return Err("invalid subscription".into());
    }
    let stop = Arc::new(AtomicBool::new(false));
    streams.0.lock().map_err(|_| "lock poisoned")?.insert(stream.clone(), stop.clone());
    thread::spawn(move || {
        let agent = ureq::AgentBuilder::new()
            .timeout_connect(Duration::from_secs(5))
            .timeout_read(Duration::from_secs(45)) // server heartbeats every 15 s
            .build();
        let mut last = after;
        let mut backoff = 1u64;
        while !stop.load(Ordering::SeqCst) {
            let call = endpoint().and_then(|ep| {
                agent
                    .get(&format!("{}/v1/projects/{}/stream?after={}", ep.url, project_id, last))
                    .set("Authorization", &format!("Bearer {}", ep.token))
                    .call()
                    .map_err(|e| e.to_string())
            });
            match call {
                Ok(resp) => {
                    send(&app, &stream, "status", None, Some("live".into()));
                    backoff = 1;
                    let reader = BufReader::new(resp.into_reader());
                    let (mut id, mut data): (Option<u64>, String) = (None, String::new());
                    for line in reader.lines() {
                        if stop.load(Ordering::SeqCst) {
                            break;
                        }
                        let Ok(line) = line else { break };
                        if line.is_empty() {
                            if let Some(i) = id {
                                if i > last && !data.is_empty() {
                                    last = i;
                                    send(&app, &stream, "event", Some(std::mem::take(&mut data)), None);
                                }
                            }
                            id = None;
                            data.clear();
                        } else if let Some(v) = line.strip_prefix("id: ") {
                            id = v.trim().parse().ok();
                        } else if let Some(v) = line.strip_prefix("data: ") {
                            data.push_str(v);
                        }
                    }
                }
                Err(e) => send(&app, &stream, "status", None, Some(format!("reconnecting: {e}"))),
            }
            if stop.load(Ordering::SeqCst) {
                break;
            }
            send(&app, &stream, "status", None, Some("reconnecting".into()));
            thread::sleep(Duration::from_secs(backoff));
            backoff = (backoff * 2).min(10);
        }
        send(&app, &stream, "status", None, Some("closed".into()));
    });
    Ok(())
}

#[tauri::command]
fn api_unsubscribe(streams: State<Streams>, stream: String) {
    if let Ok(mut m) = streams.0.lock() {
        if let Some(flag) = m.remove(&stream) {
            flag.store(true, Ordering::SeqCst);
        }
    }
}

fn main() {
    tauri::Builder::default()
        .manage(Streams::default())
        .invoke_handler(tauri::generate_handler![api_get, api_subscribe, api_unsubscribe])
        .run(tauri::generate_context!())
        .expect("error while running the Development Command Center");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn paths_are_restricted() {
        assert!(valid_path("/v1/projects"));
        assert!(valid_path("/v1/projects/dcc/events?after=10&limit=500"));
        assert!(!valid_path("/v2/x"));
        assert!(!valid_path("/v1/../secret"));
        assert!(!valid_path("/v1//x"));
        assert!(!valid_path("/v1/x y"));
        assert!(!valid_path("http://evil/v1/x"));
    }

    #[test]
    fn project_ids_are_restricted() {
        assert!(valid_project("dcc-auto"));
        assert!(!valid_project("A"));
        assert!(!valid_project("../x"));
        assert!(!valid_project("Dcc"));
    }
}
