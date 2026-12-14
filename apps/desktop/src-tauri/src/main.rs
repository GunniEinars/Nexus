// Development Command Center desktop shell (DCC-06, DECISIONS D23).
//
// The webview never sees the API token and has no network, shell or filesystem permissions. It reaches DCC
// only through three commands:
//   api_get(path)                         GET of a validated /v1/... path on the loopback API
//   api_subscribe(stream, project_id, after)   relays the SSE stream as "dcc-stream" window events, with
//                                          reconnect and resume after the last delivered seq
//   api_unsubscribe(stream)
//   api_post_command, dcc_control (supervisor/API lifecycle) and dcc_project (onboarding: validate, register,
//   archive, restore, list — D42) through the DCC launcher with validated arguments
//   terminal_open/write/resize/close/close_project/close_all/list — the owner's integrated terminal (D90; terminal.rs),
//   accepted from the `main` window only; never reachable through the API, the gateway or MCP
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::collections::HashMap;
use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

use serde::{Deserialize, Serialize};
use tauri::{Emitter, Manager, State};

mod terminal;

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
    // D72 (review): exactly http://127.0.0.1:<port> — a prefix match would accept "http://127.0.0.1:1@remote/".
    let port = ep.url.strip_prefix("http://127.0.0.1:").unwrap_or("");
    if port.is_empty() || port.len() > 5 || !port.bytes().all(|c| c.is_ascii_digit()) {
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

/// POST an owner command into the project's durable inbox (D36). Only this path is writable; the API validates the
/// contract and returns 202 "accepted" — execution is the supervisor's and is observed separately.
#[tauri::command]
fn api_post_command(project_id: String, body: String) -> Result<String, String> {
    if !valid_project(&project_id) || body.len() > 65536 {
        return Err("invalid command request".into());
    }
    let parsed: serde_json::Value = serde_json::from_str(&body).map_err(|_| "body is not JSON".to_string())?;
    if !parsed.is_object() {
        return Err("body must be an object".into());
    }
    let ep = endpoint()?;
    let resp = ureq::post(&format!("{}/v1/projects/{}/commands", ep.url, project_id))
        .set("Authorization", &format!("Bearer {}", ep.token))
        .set("Content-Type", "application/json")
        .timeout(Duration::from_secs(15))
        .send_string(&body);
    match resp {
        Ok(r) => r.into_string().map_err(|e| e.to_string()),
        Err(ureq::Error::Status(code, r)) => Err(format!("HTTP {code}: {}", r.into_string().unwrap_or_default())),
        Err(e) => Err(format!("API unreachable: {e}")),
    }
}

/// D183: upload one image (PNG/JPEG, base64 in JSON) for the owner's next principal message. Only the attachments
/// path is writable; the API checks the type, size and signature and answers `{"id": ...}`.
#[tauri::command(async)]
fn api_post_attachment(project_id: String, media_type: String, data_b64: String) -> Result<String, String> {
    if !valid_project(&project_id) || data_b64.len() > 7_000_000 || !(media_type == "image/png" || media_type == "image/jpeg") {
        return Err("HTTP 400: a PNG or JPEG image up to 5 MB is required".into());
    }
    let ep = endpoint()?;
    let body = serde_json::json!({"media_type": media_type, "data_b64": data_b64}).to_string();
    let resp = ureq::post(&format!("{}/v1/projects/{}/attachments", ep.url, project_id))
        .set("Authorization", &format!("Bearer {}", ep.token))
        .set("Content-Type", "application/json")
        .timeout(Duration::from_secs(30))
        .send_string(&body);
    match resp {
        Ok(r) => r.into_string().map_err(|e| e.to_string()),
        Err(ureq::Error::Status(code, r)) => Err(format!("HTTP {code}: {}", r.into_string().unwrap_or_default())),
        Err(e) => Err(format!("API unreachable: {e}")),
    }
}

/// G6h (D84): the owner confirms a pending mobile device after comparing the device-bound code. Validated here
/// as strictly as in the API (device id `dev-` + 10 hex, a 6-digit code); same error convention as
/// `api_post_command` (`HTTP <code>: <body>` on an HTTP error).
fn valid_remote_confirm(device_id: &str, code: &str) -> bool {
    let d = device_id.as_bytes();
    d.len() == 14
        && device_id.starts_with("dev-")
        && d[4..].iter().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(b))
        && code.len() == 6
        && code.bytes().all(|b| b.is_ascii_digit())
}

#[tauri::command(async)]
fn api_remote_confirm(device_id: String, confirmation_code: String) -> Result<String, String> {
    if !valid_remote_confirm(&device_id, &confirmation_code) {
        return Err("HTTP 400: device_id and a 6-digit confirmation_code are required".into());
    }
    let ep = endpoint()?;
    let body = serde_json::json!({"device_id": device_id, "confirmation_code": confirmation_code}).to_string();
    let resp = ureq::post(&format!("{}/v1/remote/confirm", ep.url))
        .set("Authorization", &format!("Bearer {}", ep.token))
        .set("Content-Type", "application/json")
        .timeout(Duration::from_secs(15))
        .send_string(&body);
    match resp {
        Ok(r) => r.into_string().map_err(|e| e.to_string()),
        Err(ureq::Error::Status(code, r)) => Err(format!("HTTP {code}: {}", r.into_string().unwrap_or_default())),
        Err(e) => Err(format!("API unreachable: {e}")),
    }
}

/// R1E/D89: start or stop a task preview (the API runs it at Low integrity from a committed clone). Validation mirrors
/// the server: project id like `valid_project`, task id `[A-Za-z0-9_.-]{1,64}`, name `[a-z0-9][a-z0-9_-]{0,31}`.
fn valid_preview_args(task_id: &str, name: &str, action: &str) -> bool {
    let t = task_id.as_bytes();
    let n = name.as_bytes();
    (1..=64).contains(&t.len())
        && t.iter().all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'.' | b'-'))
        && task_id != "."
        && task_id != ".."
        && (1..=32).contains(&n.len())
        && (n[0].is_ascii_lowercase() || n[0].is_ascii_digit())
        && n.iter().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || matches!(b, b'_' | b'-'))
        && matches!(action, "start" | "stop")
}

#[tauri::command(async)]
fn api_preview_control(project_id: String, task_id: String, name: String, action: String) -> Result<String, String> {
    if !valid_project(&project_id) || !valid_preview_args(&task_id, &name, &action) {
        return Err("HTTP 400: invalid preview request".into());
    }
    let ep = endpoint()?;
    let url = format!("{}/v1/projects/{}/tasks/{}/previews/{}", ep.url, project_id, task_id, name);
    let auth = format!("Bearer {}", ep.token);
    let resp = if action == "start" {
        ureq::post(&url)
            .set("Authorization", &auth)
            .set("Content-Type", "application/json")
            .timeout(Duration::from_secs(120))
            .send_string("{}")
    } else {
        ureq::delete(&url).set("Authorization", &auth).timeout(Duration::from_secs(30)).call()
    };
    match resp {
        Ok(r) => r.into_string().map_err(|e| e.to_string()),
        Err(ureq::Error::Status(code, r)) => Err(format!("HTTP {code}: {}", r.into_string().unwrap_or_default())),
        Err(e) => Err(format!("API unreachable: {e}")),
    }
}

#[derive(Deserialize)]
struct Launcher {
    python: String,
}

const CREATE_NO_WINDOW: u32 = 0x0800_0000;
// SILENT (D93): a hidden console of its own (CREATE_NO_WINDOW), not DETACHED_PROCESS. Without any console the API's
// own console children (the DCC launcher's runtime process, git, probes) would each open a visible window.
const DETACHED: u32 = 0x0000_0200; // CREATE_NEW_PROCESS_GROUP; combined with CREATE_NO_WINDOW below
const CREATE_BREAKAWAY_FROM_JOB: u32 = 0x0100_0000;

/// Creation flags for `api serve`: detached and windowless, plus breakaway when requested. Breakaway lets the API
/// outlive the desktop app if the app itself runs inside a Job Object (SECDEC §7); some jobs forbid it, so the
/// caller retries once with `breakaway = false`, which is exactly the flags used before this change.
fn api_spawn_flags(breakaway: bool) -> u32 {
    let base = DETACHED | CREATE_NO_WINDOW;
    if breakaway { base | CREATE_BREAKAWAY_FROM_JOB } else { base }
}

/// Start `dcc api serve` detached. Returns true when a refused breakaway forced the fallback flags.
fn spawn_api_detached(python: &str, launcher: &std::path::Path) -> Result<bool, String> {
    use std::os::windows::process::CommandExt;
    let spawn = |flags: u32| -> std::io::Result<std::process::Child> {
        std::process::Command::new(python)
            .arg(launcher)
            .args(["api", "serve"])
            .creation_flags(flags)
            .spawn()
    };
    if spawn(api_spawn_flags(true)).is_ok() {
        Ok(false)
    } else {
        spawn(api_spawn_flags(false))
            .map(|_| true)
            .map_err(|e| format!("could not start the API: {e}"))
    }
}

/// True while the loopback API answers `GET /v1/health` with its bearer token within a second. A missing or
/// invalid endpoint file means it is not answering.
fn api_health_answers() -> bool {
    let Ok(ep) = endpoint() else { return false };
    ureq::get(&format!("{}/v1/health", ep.url))
        .set("Authorization", &format!("Bearer {}", ep.token))
        .timeout(Duration::from_secs(1))
        .call()
        .is_ok()
}

/// Start/stop a project's supervisor or start/restart the local API through the stable DCC launcher (promoted
/// runtime only). A supervisor started here is a child of the desktop app, not of an IDE session (DCC-08).
#[tauri::command(async)]
fn dcc_control(action: String, project_id: Option<String>) -> Result<String, String> {
    use std::os::windows::process::CommandExt;
    let root = data_root();
    let launcher = root.join("bin").join("dcc.py");
    let info: Launcher = serde_json::from_str(
        &std::fs::read_to_string(root.join("bin").join("launcher.json"))
            .map_err(|_| "no promoted DCC runtime (bin/launcher.json missing)".to_string())?,
    )
    .map_err(|e| format!("invalid launcher.json: {e}"))?;
    let pid = project_id.unwrap_or_default();
    let args: Vec<String> = match action.as_str() {
        "supervisor_start" | "supervisor_stop" | "supervisor_status" => {
            if !valid_project(&pid) {
                return Err("invalid project id".into());
            }
            vec!["supervisor".into(), action.trim_start_matches("supervisor_").into(), pid]
        }
        // D59: rediscover this computer's tools, runtimes and hardware (read-only probes; writes host-profile.json)
        "host_discover" => vec!["host".into(), "discover".into(), "--json".into()],
        // D123 (APPCTL): the keeper (it restarts supervisors and the API) and the start at Windows sign-in, with
        // paths the launcher derives from this installation, so the same controls work on any computer.
        "keeper_enable" | "keeper_disable" | "keeper_status" => {
            vec!["keeper".into(), action.trim_start_matches("keeper_").into()]
        }
        // D139: "Pause all autonomy" (owner switch; every project and principal)
        "autonomy_pause" | "autonomy_resume" | "autonomy_status" => {
            vec!["autonomy".into(), action.trim_start_matches("autonomy_").into()]
        }
        // D144 (BUNDLE): the owner's audited "run anyway" for test gates waiting on a busy CPU (never the lane)
        "gate_run_anyway" => {
            vec!["gate".into(), "run-anyway".into(), "--reason".into(), "owner override from the app".into()]
        }
        // D148 (CREDIT): after a top-up the owner releases the DeepSeek credit hold (audited by the launcher)
        "provider_resume_deepseek" => {
            vec!["provider".into(), "resume".into(), "deepseek".into(), "--reason".into(),
                 "owner topped up (from the app)".into()]
        }
        // CP4 (READY R6): Update NEXUS / Roll back. The launcher starts the work detached and returns at once; the
        // app follows progress through GET /v1/update.
        "nexus_update" => vec!["runtime".into(), "update".into(), "--background".into()],
        "nexus_rollback" => vec!["runtime".into(), "rollback".into(), "--background".into()],
        "autostart_on" | "autostart_off" | "autostart_status" => {
            vec!["service".into(), "autostart".into(), action.trim_start_matches("autostart_").into()]
        }
        "api_start" => {
            let fallback = spawn_api_detached(&info.python, &launcher)?;
            return Ok(if fallback {
                "API starting (the job forbids breakaway; started with the fallback flags)".into()
            } else {
                "API starting".into()
            });
        }
        // SECDEC §7: stop first, wait for the endpoint to stop answering, then start. Starting before the old
        // process has released its pid would fail and leave no API once the old one exits, so a slow stop is an
        // error instead of a second instance.
        "api_restart" => {
            let out = std::process::Command::new(&info.python)
                .arg(&launcher)
                .args(["api", "stop"])
                .creation_flags(CREATE_NO_WINDOW)
                .output()
                .map_err(|e| format!("could not run the DCC launcher: {e}"))?;
            if !out.status.success() {
                let text = String::from_utf8_lossy(&out.stdout).to_string()
                    + &String::from_utf8_lossy(&out.stderr);
                return Err(if text.is_empty() { "could not stop the local API".into() } else { text });
            }
            let deadline = std::time::Instant::now() + Duration::from_secs(5);
            while api_health_answers() {
                if std::time::Instant::now() >= deadline {
                    return Err("the local API did not stop within 5 s; not starting a second instance".into());
                }
                thread::sleep(Duration::from_millis(250));
            }
            spawn_api_detached(&info.python, &launcher)?;
            return Ok("API restarting".into());
        }
        _ => return Err("unknown action".into()),
    };
    let out = std::process::Command::new(&info.python)
        .arg(&launcher)
        .args(&args)
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .map_err(|e| format!("could not run the DCC launcher: {e}"))?;
    let text = String::from_utf8_lossy(&out.stdout).to_string() + &String::from_utf8_lossy(&out.stderr);
    if out.status.success() { Ok(text) } else { Err(text) }
}

fn launcher_python() -> Result<(std::path::PathBuf, String), String> {
    let root = data_root();
    let info: Launcher = serde_json::from_str(
        &std::fs::read_to_string(root.join("bin").join("launcher.json"))
            .map_err(|_| "no promoted DCC runtime (bin/launcher.json missing)".to_string())?,
    )
    .map_err(|e| format!("invalid launcher.json: {e}"))?;
    Ok((root.join("bin").join("dcc.py"), info.python))
}

fn valid_credential_name(n: &str) -> bool {
    let b = n.as_bytes();
    (1..=32).contains(&b.len())
        && b[0].is_ascii_alphanumeric()
        && b.iter().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || *c == b'-' || *c == b'_')
}

/// D123 (APPCTL): the services that take a key, with whether one is stored (names and times only).
#[tauri::command(async)]
fn credential_services() -> Result<String, String> {
    use std::os::windows::process::CommandExt;
    let (launcher, python) = launcher_python()?;
    let out = std::process::Command::new(python).arg(&launcher).args(["credentials", "services"])
        .creation_flags(CREATE_NO_WINDOW).output().map_err(|e| format!("could not run the DCC launcher: {e}"))?;
    let text = String::from_utf8_lossy(&out.stdout).to_string();
    if out.status.success() { Ok(text) } else { Err(text + &String::from_utf8_lossy(&out.stderr)) }
}

/// D123 (APPCTL): store a service key typed into the desktop app. The key is written only to the launcher's
/// standard input (never argv, never the HTTP API, never a command record, never a log); the launcher encrypts it
/// with DPAPI under the owner's account. Desktop-only: the mobile gateway has no path to this.
#[tauri::command(async)]
fn credential_set(name: String, secret: String) -> Result<String, String> {
    use std::io::Write;
    use std::os::windows::process::CommandExt;
    if !valid_credential_name(&name) {
        return Err("invalid service name".into());
    }
    let key = secret.trim().to_string();
    if key.is_empty() || key.len() > 4096 || key.contains(['\r', '\n', '\0']) {
        return Err("the key is empty, too long or has line breaks".into());
    }
    let (launcher, python) = launcher_python()?;
    let mut child = std::process::Command::new(python).arg(&launcher).args(["credentials", "set", &name, "--stdin"])
        .stdin(std::process::Stdio::piped()).stdout(std::process::Stdio::piped()).stderr(std::process::Stdio::piped())
        .creation_flags(CREATE_NO_WINDOW).spawn().map_err(|e| format!("could not run the DCC launcher: {e}"))?;
    {
        let mut stdin = child.stdin.take().ok_or("no stdin")?;
        stdin.write_all(key.as_bytes()).and_then(|_| stdin.write_all(b"\n")).map_err(|e| e.to_string())?;
    }
    drop(key);
    let out = child.wait_with_output().map_err(|e| e.to_string())?;
    let text = String::from_utf8_lossy(&out.stdout).to_string();
    if out.status.success() { Ok(text) } else { Err(text + &String::from_utf8_lossy(&out.stderr)) }
}

/// D123 (APPCTL): remove a stored service key.
#[tauri::command(async)]
fn credential_remove(name: String) -> Result<String, String> {
    use std::os::windows::process::CommandExt;
    if !valid_credential_name(&name) {
        return Err("invalid service name".into());
    }
    let (launcher, python) = launcher_python()?;
    let out = std::process::Command::new(python).arg(&launcher).args(["credentials", "remove", &name])
        .creation_flags(CREATE_NO_WINDOW).output().map_err(|e| format!("could not run the DCC launcher: {e}"))?;
    let text = String::from_utf8_lossy(&out.stdout).to_string();
    if out.status.success() { Ok(text) } else { Err(text + &String::from_utf8_lossy(&out.stderr)) }
}

/// FINISH_PLAN (G3/G4/G5): owner actions with arguments: merge the integration branch into main, push main, switch
/// the principal's Claude account, create a project. The app confirms first; here the action name and project id are
/// checked and the arguments must be a JSON object. The request reaches the launcher only on its standard input
/// (never argv, so no value can become an option); the launcher validates, runs and audits it (`dcc owner-action`).
#[tauri::command(async)]
fn owner_action(action: String, project_id: Option<String>, args: String) -> Result<String, String> {
    use std::io::Write;
    use std::os::windows::process::CommandExt;
    const ACTIONS: [&str; 4] = ["merge_integration", "push_main", "switch_claude_account", "create_project"];
    if !ACTIONS.contains(&action.as_str()) {
        return Err("unknown owner action".into());
    }
    if let Some(p) = &project_id {
        if !valid_project(p) {
            return Err("invalid project id".into());
        }
    }
    if args.len() > 16384 {
        return Err("the arguments are too large".into());
    }
    let parsed: serde_json::Value = serde_json::from_str(&args).map_err(|_| "invalid arguments".to_string())?;
    if !parsed.is_object() {
        return Err("invalid arguments".into());
    }
    let request = serde_json::json!({"action": action, "project_id": project_id, "args": parsed}).to_string();
    let (launcher, python) = launcher_python()?;
    let mut child = std::process::Command::new(python).arg(&launcher).arg("owner-action")
        .stdin(std::process::Stdio::piped()).stdout(std::process::Stdio::piped()).stderr(std::process::Stdio::piped())
        .creation_flags(CREATE_NO_WINDOW).spawn().map_err(|e| format!("could not run the DCC launcher: {e}"))?;
    {
        let mut stdin = child.stdin.take().ok_or("no stdin")?;
        stdin.write_all(request.as_bytes()).map_err(|e| e.to_string())?;
    }
    let out = child.wait_with_output().map_err(|e| e.to_string())?;
    let text = String::from_utf8_lossy(&out.stdout).trim().to_string();
    if out.status.success() && serde_json::from_str::<serde_json::Value>(&text).is_ok() {
        Ok(text)
    } else {
        Err(text + &String::from_utf8_lossy(&out.stderr))
    }
}

/// Absolute local Windows path typed by the owner: drive-letter form, bounded, no control characters.
fn valid_repo_path(p: &str) -> bool {
    let b = p.as_bytes();
    (3..=1024).contains(&b.len())
        && b[0].is_ascii_alphabetic()
        && b[1] == b':'
        && (b[2] == b'\\' || b[2] == b'/')
        && !p.chars().any(|c| c.is_control())
}

fn valid_model(m: &str) -> bool {
    (1..=100).contains(&m.len()) && m.chars().all(|c| c.is_ascii_alphanumeric() || "._/:-".contains(c))
}

/// Project onboarding through the DCC launcher (D42): validate (writes nothing), register, archive, restore, list.
/// Every value is validated here and passed as one `--option=value` argument, so no value can become an option.
#[tauri::command]
fn dcc_project(action: String, args: HashMap<String, String>) -> Result<String, String> {
    use std::os::windows::process::CommandExt;
    let root = data_root();
    let launcher = root.join("bin").join("dcc.py");
    let info: Launcher = serde_json::from_str(
        &std::fs::read_to_string(root.join("bin").join("launcher.json"))
            .map_err(|_| "no promoted DCC runtime (bin/launcher.json missing)".to_string())?,
    )
    .map_err(|e| format!("invalid launcher.json: {e}"))?;
    let get = |k: &str| args.get(k).map(|v| v.trim().to_string()).filter(|v| !v.is_empty());
    let id_arg = |required: bool| -> Result<Option<String>, String> {
        match get("id") {
            Some(id) if valid_project(&id) => Ok(Some(id)),
            Some(_) => Err("invalid project id".into()),
            None if required => Err("project id required".into()),
            None => Ok(None),
        }
    };
    let mut argv: Vec<String> = vec!["project".into()];
    match action.as_str() {
        "validate" | "init" => {
            let repo = get("repo").ok_or("repository path required")?;
            if !valid_repo_path(&repo) {
                return Err("repository path must be an absolute local path such as C:\\path\\to\\repo".into());
            }
            argv.push(action.clone());
            argv.push(format!("--repo={repo}"));
            if action == "validate" {
                if let Some(id) = id_arg(false)? {
                    argv.push(format!("--id={id}"));
                }
            } else {
                argv.push(format!("--id={}", id_arg(true)?.unwrap_or_default()));
                if let Some(name) = get("name") {
                    if name.chars().count() > 80 || name.chars().any(|c| c.is_control()) {
                        return Err("invalid project name".into());
                    }
                    argv.push(format!("--name={name}"));
                }
                for (key, opt) in [("worker_model", "--worker-model"), ("architect_model", "--architect-model")] {
                    let m = get(key).ok_or(format!("{key} required"))?;
                    if !valid_model(&m) {
                        return Err(format!("invalid {key}"));
                    }
                    argv.push(format!("{opt}={m}"));
                }
                let n: u32 = get("max_workers").unwrap_or_else(|| "2".into()).parse().map_err(|_| "invalid max_workers")?;
                if !(1..=8).contains(&n) {
                    return Err("max_workers must be 1..8".into());
                }
                argv.push(format!("--max-workers={n}"));
            }
        }
        "archive" | "restore" => {
            argv.push(action.clone());
            argv.push(id_arg(true)?.unwrap_or_default());
        }
        "list" => argv.extend(["list".to_string(), "--json".to_string(), "--all".to_string()]),
        _ => return Err("unknown project action".into()),
    }
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    let out = std::process::Command::new(&info.python)
        .arg(&launcher)
        .args(&argv)
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .map_err(|e| format!("could not run the DCC launcher: {e}"))?;
    let stdout = String::from_utf8_lossy(&out.stdout).to_string();
    // validate reports failed checks as JSON with exit code 3: a result, not an error
    if out.status.success() || (action == "validate" && out.status.code() == Some(3)) {
        Ok(stdout)
    } else {
        Err(stdout + &String::from_utf8_lossy(&out.stderr))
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

/// D90: terminal commands are accepted from the main window only (no other window or webview can attach).
fn main_window_only(window: &tauri::Window) -> Result<(), String> {
    if window.label() == "main" { Ok(()) } else { Err("terminal commands are accepted from the main window only".into()) }
}

#[tauri::command(async)]
#[allow(clippy::too_many_arguments)]
fn terminal_open(window: tauri::Window, app: tauri::AppHandle, terms: State<'_, terminal::Terminals>,
                 project_id: String, task_id: Option<String>, profile: String, cols: u16, rows: u16)
                 -> Result<terminal::SessionInfo, String> {
    main_window_only(&window)?;
    terms.open(terminal::window_sink(app), terminal::OpenRequest { project_id, task_id, profile, cols, rows })
}

#[tauri::command]
fn terminal_write(window: tauri::Window, terms: State<'_, terminal::Terminals>, session_id: String, data: String)
                  -> Result<(), String> {
    main_window_only(&window)?;
    terms.write(&session_id, &data)
}

#[tauri::command]
fn terminal_resize(window: tauri::Window, terms: State<'_, terminal::Terminals>, session_id: String, cols: u16,
                   rows: u16) -> Result<(), String> {
    main_window_only(&window)?;
    terms.resize(&session_id, cols, rows)
}

#[tauri::command]
fn terminal_close(window: tauri::Window, terms: State<'_, terminal::Terminals>, session_id: String)
                  -> Result<(), String> {
    main_window_only(&window)?;
    terms.close(&session_id)
}

/// Emergency stop for a project closes its task sandboxes (D90); owner sessions are closed only on request.
#[tauri::command]
fn terminal_close_project(window: tauri::Window, terms: State<'_, terminal::Terminals>, project_id: String,
                          profile: Option<String>) -> Result<usize, String> {
    main_window_only(&window)?;
    if !valid_project(&project_id) || profile.as_deref().map_or(false, |p| p != "owner" && p != "task-low") {
        return Err("invalid request".into());
    }
    Ok(terms.close_where(Some(&project_id), profile.as_deref()))
}

#[tauri::command]
fn terminal_close_all(window: tauri::Window, terms: State<'_, terminal::Terminals>) -> Result<usize, String> {
    main_window_only(&window)?;
    Ok(terms.close_where(None, None))
}

#[tauri::command]
fn terminal_list(window: tauri::Window, terms: State<'_, terminal::Terminals>)
                 -> Result<Vec<terminal::SessionInfo>, String> {
    main_window_only(&window)?;
    Ok(terms.list())
}

/// D157 (owner rule APPSMOKE): once per start, the app reports that its window, webview and code loaded and the
/// local API answered. The updater launches the installed app the way the shortcut does and waits for this file
/// before an update counts as done. Main window only; a fixed location; numbers only.
#[tauri::command]
fn app_heartbeat(window: tauri::Window, api_ok: bool, projects: u32) -> Result<(), String> {
    if window.label() != "main" {
        return Err("main window only".into());
    }
    let dir = data_root().join("app").join("heartbeats");
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let exe = std::env::current_exe().map(|p| p.display().to_string()).unwrap_or_default();
    let utc = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
    let body = serde_json::json!({"pid": std::process::id(), "exe": exe, "api_ok": api_ok, "projects": projects,
                                  "unix_time": utc});
    let pid = std::process::id();
    let tmp = dir.join(format!(".{pid}.tmp"));
    std::fs::write(&tmp, body.to_string()).map_err(|e| e.to_string())?;
    std::fs::rename(&tmp, dir.join(format!("{pid}.json"))).map_err(|e| e.to_string())
}

/// D160 (owner, 2026-12-10): WebView2 honours environment overrides such as WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS
/// (`--remote-debugging-port=...` lets any local process, a Low worker included, drive the app). Normal starts drop
/// them before any webview exists; only the explicit owner/test flag NEXUS_ALLOW_WEBVIEW_DEBUG=1 keeps them.
const WEBVIEW_OVERRIDES: &[&str] = &[
    "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
    "WEBVIEW2_BROWSER_EXECUTABLE_FOLDER",
    "WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER",
];

/// D162 (app audit #3): on a normal exit the app marks its heartbeat "exited", so the keeper can tell a clean close
/// from an unexpected end (crash, killed, or a debugging tool closing the page).
fn record_clean_exit() {
    let f = data_root().join("app").join("heartbeats").join(format!("{}.json", std::process::id()));
    if let Ok(text) = std::fs::read_to_string(&f) {
        if let Ok(mut v) = serde_json::from_str::<serde_json::Value>(&text) {
            let t = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
            v["exited"] = serde_json::json!(true);
            v["exit_unix_time"] = serde_json::json!(t);
            let _ = std::fs::write(&f, v.to_string());
        }
    }
}

fn webview_overrides_to_drop(allow_flag: Option<&str>) -> &'static [&'static str] {
    if allow_flag == Some("1") {
        &[]
    } else {
        WEBVIEW_OVERRIDES
    }
}

fn main() {
    let allow = std::env::var("NEXUS_ALLOW_WEBVIEW_DEBUG").ok();
    for name in webview_overrides_to_drop(allow.as_deref()) {
        std::env::remove_var(name);
    }
    tauri::Builder::default()
        .manage(Streams::default())
        .manage(terminal::Terminals::default())
        .on_window_event(|window, event| {
            if window.label() == "main" && matches!(event, tauri::WindowEvent::Destroyed) {
                window.app_handle().state::<terminal::Terminals>().close_where(None, None);
            }
        })
        .invoke_handler(tauri::generate_handler![api_get, api_post_command, api_post_attachment, api_remote_confirm, api_preview_control, dcc_control, dcc_project, credential_services, credential_set, credential_remove, api_subscribe, api_unsubscribe, terminal_open, terminal_write, terminal_resize, terminal_close, terminal_close_project, terminal_close_all, terminal_list, app_heartbeat, owner_action])
        .build(tauri::generate_context!())
        .expect("error while building the Development Command Center")
        .run(|_app, event| {
            if let tauri::RunEvent::Exit = event {
                record_clean_exit();
            }
        });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn webview_debug_overrides_are_dropped_unless_the_owner_flag_is_set() {
        for flag in [None, Some(""), Some("0"), Some("true"), Some("yes")] {
            let drop = webview_overrides_to_drop(flag);
            assert!(drop.contains(&"WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"), "flag {flag:?}");
            assert!(drop.contains(&"WEBVIEW2_BROWSER_EXECUTABLE_FOLDER"), "flag {flag:?}");
        }
        assert!(webview_overrides_to_drop(Some("1")).is_empty()); // the explicit owner/test flag (D26)
    }

    #[test]
    fn onboarding_arguments_are_restricted() {
        assert!(valid_repo_path("C:\\Users\\someone\\repo"));
        assert!(valid_repo_path("d:/work/repo"));
        assert!(!valid_repo_path("--repo=x"));
        assert!(!valid_repo_path("relative\\repo"));
        assert!(!valid_repo_path("\\\\server\\share\\repo"));
        assert!(!valid_repo_path("C:\\repo\nnext"));
        assert!(!valid_repo_path("C:"));
        assert!(valid_model("deepseek/deepseek-flash"));
        assert!(valid_model("opus"));
        assert!(!valid_model("x y"));
        assert!(!valid_model(""));
        assert!(!valid_model("a;b"));
    }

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

    #[test]
    fn preview_args_validation() {
        assert!(valid_preview_args("R1E", "web", "start"));
        assert!(valid_preview_args("t-1.x", "app_2", "stop"));
        assert!(!valid_preview_args("..", "web", "start"));
        assert!(!valid_preview_args("R1E", "Web", "start"));
        assert!(!valid_preview_args("R1E", "-web", "start"));
        assert!(!valid_preview_args("R1E", "web", "restart"));
        assert!(!valid_preview_args("a/b", "web", "start"));
        assert!(!valid_preview_args("", "web", "start"));
    }

    #[test]
    fn remote_confirm_validation() {
        assert!(valid_remote_confirm("dev-0123456789", "123456"));
        assert!(valid_remote_confirm("dev-abcdefabcd", "000000"));
        assert!(!valid_remote_confirm("dev-012345678", "123456"));
        assert!(!valid_remote_confirm("dev-ABCDEF0123", "123456"));
        assert!(!valid_remote_confirm("dev-0123456789", "12345"));
        assert!(!valid_remote_confirm("dev-0123456789", "12345a"));
        assert!(!valid_remote_confirm("xyz-0123456789", "123456"));
    }

    #[test]
    fn api_spawn_flags_add_breakaway_only_when_asked() {
        let fallback = DETACHED | CREATE_NO_WINDOW;
        assert_eq!(api_spawn_flags(false), fallback);
        assert_eq!(api_spawn_flags(true), fallback | CREATE_BREAKAWAY_FROM_JOB);
        assert_eq!(api_spawn_flags(true) & CREATE_BREAKAWAY_FROM_JOB, CREATE_BREAKAWAY_FROM_JOB);
        assert_eq!(api_spawn_flags(false) & CREATE_BREAKAWAY_FROM_JOB, 0);
    }
}
