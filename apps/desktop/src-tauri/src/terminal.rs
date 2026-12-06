// Integrated terminal (WS5; DECISIONS D90; docs/research/terminal.md; supply chain:
// docs/security/SUPPLY_CHAIN_TERMINAL_2026-12-06.md).
//
// Owner-initiated only. These commands are Tauri IPC accepted from the `main` window and are never exposed through
// the local API, the remote gateway, MCP or a principal broker verb, so no agent can reach a terminal.
//   owner     PowerShell at Medium in the project's main checkout or a task worktree ("NOT A SANDBOX")
//   task-low  a Medium helper (`dcc terminal-host`) inside the pseudo console, which clones the task's committed HEAD
//             and runs PowerShell at Low integrity in that clone (lowpreview mechanism, D89)
// Every session's root process is assigned to a NEXUS-owned Job Object (KILL_ON_JOB_CLOSE) right after spawn; the
// pid cannot be reused meanwhile because conpty holds the process handle. Close: drop the writer, keep draining,
// drop the conpty Process (ClosePseudoConsole) on the session thread, then close the job, which ends what the
// session left behind (owned processes only, D34). TerminateProcess on the shell is never called.
// Terminal bytes are never written to the store, logs, events or the remote gateway.
use std::collections::HashMap;
use std::ffi::c_void;
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::mpsc::{self, Receiver, RecvTimeoutError, Sender, SyncSender};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use serde::Serialize;
use tauri::Emitter;

pub const MAX_SESSIONS: usize = 4;
pub const MAX_WRITE: usize = 64 * 1024;
const READ_CHUNK: usize = 8 * 1024;
const EVENT_MAX: usize = 16 * 1024;
const CHANNEL_DEPTH: usize = 256;
/// Upper bound on events per second to the webview. A faster producer fills the channel, which blocks the reader
/// and so the pseudo console and the shell: backpressure without dropping bytes.
const EMIT_INTERVAL: Duration = Duration::from_millis(4);
const TASK_LOW_JOB_MEMORY: usize = 4 << 30;

// ---------------------------------------------------------------------------------------------- Win32 (kernel32)

#[repr(C)]
#[derive(Default)]
struct BasicLimits {
    per_process_user_time: i64,
    per_job_user_time: i64,
    limit_flags: u32,
    min_ws: usize,
    max_ws: usize,
    active_process_limit: u32,
    affinity: usize,
    priority_class: u32,
    scheduling_class: u32,
}

#[repr(C)]
#[derive(Default)]
struct IoCounters([u64; 6]);

#[repr(C)]
#[derive(Default)]
struct ExtendedLimits {
    basic: BasicLimits,
    io: IoCounters,
    process_memory_limit: usize,
    job_memory_limit: usize,
    peak_process_memory: usize,
    peak_job_memory: usize,
}

const JOB_OBJECT_EXTENDED_LIMIT_INFORMATION: i32 = 9;
const JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE: u32 = 0x2000;
const JOB_OBJECT_LIMIT_JOB_MEMORY: u32 = 0x0200;
const PROCESS_SET_QUOTA: u32 = 0x0100;
const PROCESS_TERMINATE: u32 = 0x0001;
const PROCESS_QUERY_LIMITED_INFORMATION: u32 = 0x1000;

#[link(name = "kernel32")]
extern "system" {
    fn CreateJobObjectW(attributes: *const c_void, name: *const u16) -> isize;
    fn SetInformationJobObject(job: isize, class: i32, info: *const c_void, len: u32) -> i32;
    fn AssignProcessToJobObject(job: isize, process: isize) -> i32;
    fn OpenProcess(access: u32, inherit: i32, pid: u32) -> isize;
    fn CloseHandle(handle: isize) -> i32;
}

#[link(name = "bcrypt")]
extern "system" {
    fn BCryptGenRandom(alg: *mut c_void, buf: *mut u8, len: u32, flags: u32) -> i32;
}

/// A NEXUS-owned Job Object. Dropping it closes the handle; with KILL_ON_JOB_CLOSE that ends every process still in
/// the job, which are only processes this session started.
struct Job(isize);

impl Job {
    fn new(memory_limit: Option<usize>) -> Result<Job, String> {
        let h = unsafe { CreateJobObjectW(std::ptr::null(), std::ptr::null()) };
        if h == 0 {
            return Err(format!("CreateJobObject failed: {}", std::io::Error::last_os_error()));
        }
        let job = Job(h);
        let mut info = ExtendedLimits::default();
        info.basic.limit_flags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        if let Some(m) = memory_limit {
            info.basic.limit_flags |= JOB_OBJECT_LIMIT_JOB_MEMORY;
            info.job_memory_limit = m;
        }
        let ok = unsafe {
            SetInformationJobObject(h, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, &info as *const _ as *const c_void,
                                    std::mem::size_of::<ExtendedLimits>() as u32)
        };
        if ok == 0 {
            return Err(format!("SetInformationJobObject failed: {}", std::io::Error::last_os_error()));
        }
        Ok(job)
    }

    fn assign(&self, pid: u32) -> Result<(), String> {
        let p = unsafe { OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION, 0, pid) };
        if p == 0 {
            return Err(format!("OpenProcess({pid}) failed: {}", std::io::Error::last_os_error()));
        }
        let ok = unsafe { AssignProcessToJobObject(self.0, p) };
        let err = std::io::Error::last_os_error();
        unsafe { CloseHandle(p) };
        if ok == 0 { Err(format!("AssignProcessToJobObject failed: {err}")) } else { Ok(()) }
    }
}

impl Drop for Job {
    fn drop(&mut self) {
        unsafe { CloseHandle(self.0) };
    }
}

pub fn random_id() -> Result<String, String> {
    let mut b = [0u8; 16];
    // BCRYPT_USE_SYSTEM_PREFERRED_RNG
    let st = unsafe { BCryptGenRandom(std::ptr::null_mut(), b.as_mut_ptr(), 16, 0x0000_0002) };
    if st != 0 {
        return Err(format!("BCryptGenRandom failed: {st:#x}"));
    }
    Ok(b.iter().map(|x| format!("{x:02x}")).collect())
}

// ------------------------------------------------------------------------------------------------------- types

#[derive(Serialize, Clone, Debug)]
pub struct SessionInfo {
    pub session_id: String,
    pub project_id: String,
    pub task_id: Option<String>,
    pub profile: String,
    pub integrity: String,
    pub cwd: String,
    pub shell: String,
    pub started_utc: String,
    pub state: String,
    pub exit_code: Option<u32>,
}

#[derive(Serialize, Clone, Debug)]
pub struct TermEvent {
    pub session_id: String,
    pub kind: &'static str,
    pub data: Option<String>,
    pub exit_code: Option<u32>,
    pub detail: Option<String>,
}

enum Control {
    Resize(i16, i16),
    Close,
}

type SharedWriter = Arc<Mutex<Option<conpty::io::PipeWriter>>>;

struct Session {
    info: Arc<Mutex<SessionInfo>>,
    writer: SharedWriter,
    control: Sender<Control>,
}

#[derive(Default)]
pub struct Terminals(Mutex<HashMap<String, Session>>);

// -------------------------------------------------------------------------------------------------- validation

pub fn valid_task(id: &str) -> bool {
    let b = id.as_bytes();
    (1..=64).contains(&b.len())
        && b.iter().all(|c| c.is_ascii_alphanumeric() || matches!(c, b'_' | b'.' | b'-'))
        && id != "."
        && id != ".."
}

pub fn valid_size(cols: u16, rows: u16) -> bool {
    (20..=400).contains(&cols) && (5..=200).contains(&rows)
}

pub fn valid_session(id: &str) -> bool {
    id.len() == 32 && id.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
}

fn utc_now() -> String {
    let s = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0) as i64;
    let (days, rem) = (s.div_euclid(86_400), s.rem_euclid(86_400));
    // civil-from-days (H. Hinnant)
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + if m <= 2 { 1 } else { 0 };
    format!("{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}Z", rem / 3600, rem % 3600 / 60, rem % 60)
}

/// Longest prefix of `buf` that is complete UTF-8; the rest (an incomplete trailing sequence) is carried over.
pub fn utf8_split(buf: &[u8]) -> usize {
    match std::str::from_utf8(buf) {
        Ok(_) => buf.len(),
        Err(e) if e.error_len().is_none() => e.valid_up_to(),
        Err(_) => buf.len(), // invalid bytes: emitted lossily, never carried forever
    }
}

fn system_root() -> PathBuf {
    PathBuf::from(std::env::var("SystemRoot").unwrap_or_else(|_| "C:\\Windows".into()))
}

fn powershell() -> PathBuf {
    system_root().join("System32").join("WindowsPowerShell").join("v1.0").join("powershell.exe")
}

/// Environment allowlist (terminal.md §6.5). No DCC, provider or other secrets reach the shell.
const ENV_KEEP: &[&str] = &[
    "SystemRoot", "windir", "SystemDrive", "ComSpec", "PATHEXT", "PATH", "TEMP", "TMP", "USERPROFILE", "HOMEDRIVE",
    "HOMEPATH", "APPDATA", "LOCALAPPDATA", "ProgramData", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432",
    "CommonProgramFiles", "CommonProgramFiles(x86)", "CommonProgramW6432", "USERNAME", "USERDOMAIN", "COMPUTERNAME",
    "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS", "PUBLIC", "LANG",
];

fn base_env() -> Vec<(String, String)> {
    let mut env: Vec<(String, String)> = std::env::vars()
        .filter(|(k, _)| ENV_KEEP.iter().any(|w| w.eq_ignore_ascii_case(k)))
        .collect();
    let sys = system_root();
    env.push(("PSModulePath".into(), format!("{};{}",
        sys.join("System32").join("WindowsPowerShell").join("v1.0").join("Modules").display(),
        PathBuf::from(std::env::var("ProgramFiles").unwrap_or_else(|_| "C:\\Program Files".into()))
            .join("WindowsPowerShell").join("Modules").display())));
    env.push(("TERM".into(), "xterm-256color".into()));
    env.push(("COLORTERM".into(), "truecolor".into()));
    env
}

fn quote(p: &Path) -> Result<String, String> {
    let s = p.to_string_lossy().to_string();
    if s.contains('"') || s.chars().any(|c| c.is_control()) {
        return Err("unsafe path for a command line".into());
    }
    Ok(format!("\"{s}\""))
}

/// The dedicated, non-packaged CPython (D83) for the Medium helper: unlike the Store Python it stays inside jobs (N6).
fn helper_python() -> Result<PathBuf, String> {
    let root = PathBuf::from(std::env::var("USERPROFILE").unwrap_or_default()).join(".nexus-tools").join("python");
    let mut best: Option<(Vec<u32>, PathBuf)> = None;
    for e in std::fs::read_dir(&root).map_err(|_| "dedicated Python runtime not provisioned (D83)".to_string())? {
        let Ok(e) = e else { continue };
        let name = e.file_name().to_string_lossy().to_string();
        let parts: Vec<u32> = name.split('.').filter_map(|x| x.parse().ok()).collect();
        if parts.len() != 3 || name.split('.').count() != 3 {
            continue;
        }
        let exe = e.path().join("python.exe");
        if exe.is_file() && e.path().join("nexus-agent-python.json").is_file()
            && best.as_ref().map_or(true, |(v, _)| parts > *v) {
            best = Some((parts, exe));
        }
    }
    best.map(|(_, p)| p).ok_or_else(|| "dedicated Python runtime not provisioned (D83)".into())
}

fn runtime_dcc() -> Result<PathBuf, String> {
    let cur: serde_json::Value = serde_json::from_str(
        &std::fs::read_to_string(crate::data_root().join("runtime").join("current.json"))
            .map_err(|_| "no promoted runtime".to_string())?,
    ).map_err(|e| format!("invalid current.json: {e}"))?;
    let id = cur["runtime"].as_str().unwrap_or("");
    if id.is_empty() || !id.bytes().all(|c| c.is_ascii_hexdigit()) {
        return Err("invalid runtime id".into());
    }
    let p = crate::data_root().join("runtime").join(id).join("src").join("command_center").join("dcc.py");
    if p.is_file() { Ok(p) } else { Err("promoted runtime has no dcc.py".into()) }
}

fn api_json(path: &str) -> Result<serde_json::Value, String> {
    let ep = crate::endpoint()?;
    let r = ureq::get(&format!("{}{}", ep.url, path))
        .set("Authorization", &format!("Bearer {}", ep.token))
        .timeout(Duration::from_secs(15))
        .call()
        .map_err(|e| format!("API: {e}"))?;
    let text = r.into_string().map_err(|e| format!("API: {e}"))?;
    serde_json::from_str(&text).map_err(|e| format!("API: {e}"))
}

/// Working directory for an owner session: the registered main checkout, or the task's worktree as the API reports
/// it. Never a path from the webview. Must be an existing git checkout outside the system and state directories.
fn owner_cwd(project_id: &str, task_id: Option<&str>) -> Result<PathBuf, String> {
    let raw = match task_id {
        None => {
            let v = api_json("/v1/projects")?;
            v["projects"].as_array().and_then(|a| a.iter().find(|p| p["id"] == project_id))
                .and_then(|p| p["repo"].as_str()).map(String::from)
                .ok_or("project not registered")?
        }
        Some(t) => {
            let v = api_json(&format!("/v1/projects/{project_id}/snapshot"))?;
            let tasks = v["tasks"].as_array().cloned().unwrap_or_default();
            tasks.iter().find(|x| x["id"] == t).and_then(|x| x["worktree"].as_str()).map(String::from)
                .ok_or("task has no worktree")?
        }
    };
    let p = PathBuf::from(&raw);
    let c = p.canonicalize().map_err(|_| "working directory does not exist".to_string())?;
    if !p.is_absolute() || !c.join(".git").exists() {
        return Err("working directory is not a git checkout".into());
    }
    let low = c.to_string_lossy().to_lowercase();
    let sys = system_root().canonicalize().unwrap_or_else(|_| system_root()).to_string_lossy().to_lowercase();
    let state = crate::data_root().canonicalize().unwrap_or_else(|_| crate::data_root()).to_string_lossy().to_lowercase();
    if low.starts_with(&sys) {
        return Err("system directories are refused".into());
    }
    if low.starts_with(&state) && !state_path_allowed(&low[state.len()..]) {
        return Err("NEXUS state directories are refused".into());
    }
    Ok(p)
}

/// Inside the data root only registered checkouts are terminal directories: `work\<project>` (managed clones such as
/// dcc-auto) and `projects\<project>\worktrees\<task>`. Never `projects\<p>\state`, `runtime`, `api`, `bin` or the
/// data root itself. `rest` is the lowercase path after the data root.
pub fn state_path_allowed(rest: &str) -> bool {
    let parts: Vec<&str> = rest.split('\\').filter(|s| !s.is_empty()).collect();
    match parts.as_slice() {
        ["work", _project, ..] => true,
        ["projects", _project, "worktrees", _task, ..] => true,
        _ => false,
    }
}

// ------------------------------------------------------------------------------------------------- the sessions

/// Where session events go: the main window in the app, a collector in tests.
pub type Sink = Arc<dyn Fn(TermEvent) + Send + Sync>;

pub fn window_sink(app: tauri::AppHandle) -> Sink {
    Arc::new(move |ev| {
        let _ = app.emit_to("main", "nexus-terminal", ev);
    })
}

/// A resolved launch: built only by `Terminals::open` (or tests), never from webview strings.
struct Spawn {
    cmdline: String,
    cwd: PathBuf,
    env: Vec<(String, String)>,
    mem: Option<usize>,
    integrity: &'static str,
    shell: String,
}

pub struct OpenRequest {
    pub project_id: String,
    pub task_id: Option<String>,
    pub profile: String,
    pub cols: u16,
    pub rows: u16,
}

impl Terminals {
    pub fn open(&self, sink: Sink, req: OpenRequest) -> Result<SessionInfo, String> {
        if !crate::valid_project(&req.project_id) || !valid_size(req.cols, req.rows)
            || req.task_id.as_deref().map_or(false, |t| !valid_task(t)) {
            return Err("invalid terminal request".into());
        }
        {
            let m = self.0.lock().map_err(|_| "lock poisoned")?;
            let live = m.values().filter(|s| s.info.lock().map(|i| i.state != "ended").unwrap_or(false)).count();
            if live >= MAX_SESSIONS {
                return Err(format!("at most {MAX_SESSIONS} terminal sessions"));
            }
        }
        let spec = match req.profile.as_str() {
            "owner" => Spawn {
                cmdline: format!("{} -NoLogo -NoProfile", quote(&powershell())?),
                cwd: owner_cwd(&req.project_id, req.task_id.as_deref())?,
                env: base_env(), mem: None, integrity: "medium", shell: "powershell -NoLogo -NoProfile".into(),
            },
            "task-low" => {
                let task = req.task_id.clone().ok_or("a task sandbox needs a task")?;
                let py = helper_python()?;
                let dcc = runtime_dcc()?;
                let mut env = base_env();
                env.push(("DCC_DATA_ROOT".into(), crate::data_root().to_string_lossy().to_string()));
                env.push(("PYTHONNOUSERSITE".into(), "1".into()));
                env.push(("PYTHONDONTWRITEBYTECODE".into(), "1".into()));
                Spawn {
                    cmdline: format!("{} {} terminal-host {} {}", quote(&py)?, quote(&dcc)?, req.project_id, task),
                    cwd: crate::data_root(), env, mem: Some(TASK_LOW_JOB_MEMORY), integrity: "low",
                    shell: "powershell (Low, task clone)".into(),
                }
            }
            _ => return Err("unknown terminal profile".into()),
        };
        self.start(sink, req, spec)
    }

    fn start(&self, sink: Sink, req: OpenRequest, spec: Spawn) -> Result<SessionInfo, String> {
        let Spawn { cmdline, cwd, env, mem, integrity, shell } = spec;
        let id = random_id()?;
        let info = Arc::new(Mutex::new(SessionInfo {
            session_id: id.clone(), project_id: req.project_id.clone(), task_id: req.task_id.clone(),
            profile: req.profile.clone(), integrity: integrity.into(), cwd: cwd.to_string_lossy().to_string(),
            shell, started_utc: utc_now(), state: "running".into(), exit_code: None,
        }));
        let writer: SharedWriter = Arc::new(Mutex::new(None));
        let (ctl_tx, ctl_rx) = mpsc::channel::<Control>();
        let (ready_tx, ready_rx) = mpsc::channel::<Result<(), String>>();
        {
            let (info, writer, sink, id) = (info.clone(), writer.clone(), sink.clone(), id.clone());
            let size = (req.cols as i16, req.rows as i16);
            thread::spawn(move || session_thread(sink, id, info, writer, ctl_rx, ready_tx, cmdline, cwd, env, mem, size));
        }
        ready_rx.recv_timeout(Duration::from_secs(30)).map_err(|_| "terminal did not start".to_string())??;
        let snapshot = info.lock().map_err(|_| "lock poisoned")?.clone();
        self.0.lock().map_err(|_| "lock poisoned")?.insert(id, Session { info, writer, control: ctl_tx });
        Ok(snapshot)
    }

    pub fn write(&self, id: &str, data: &str) -> Result<(), String> {
        if !valid_session(id) || data.len() > MAX_WRITE {
            return Err("invalid terminal write".into());
        }
        let w = {
            let m = self.0.lock().map_err(|_| "lock poisoned")?;
            m.get(id).ok_or("no such terminal session")?.writer.clone()
        };
        let mut g = w.lock().map_err(|_| "lock poisoned")?;
        let pw = g.as_mut().ok_or("terminal session is closed")?;
        pw.write_all(data.as_bytes()).map_err(|e| format!("terminal write: {e}"))
    }

    pub fn resize(&self, id: &str, cols: u16, rows: u16) -> Result<(), String> {
        if !valid_session(id) || !valid_size(cols, rows) {
            return Err("invalid terminal resize".into());
        }
        let m = self.0.lock().map_err(|_| "lock poisoned")?;
        let s = m.get(id).ok_or("no such terminal session")?;
        s.control.send(Control::Resize(cols as i16, rows as i16)).map_err(|_| "terminal session ended".into())
    }

    /// Idempotent. The writer is dropped first, then the session thread tears the console down.
    pub fn close(&self, id: &str) -> Result<(), String> {
        if !valid_session(id) {
            return Err("invalid terminal session".into());
        }
        let mut m = self.0.lock().map_err(|_| "lock poisoned")?;
        if let Some(s) = m.get(id) {
            if let Ok(mut w) = s.writer.lock() {
                w.take();
            }
            let _ = s.control.send(Control::Close);
            let ended = s.info.lock().map(|i| i.state == "ended").unwrap_or(true);
            if ended {
                m.remove(id);
            }
        }
        Ok(())
    }

    /// Close sessions matching a filter (project and/or profile); used by close-all and emergency stop.
    pub fn close_where(&self, project_id: Option<&str>, profile: Option<&str>) -> usize {
        let ids: Vec<String> = match self.0.lock() {
            Ok(m) => m.iter().filter(|(_, s)| {
                s.info.lock().map(|i| project_id.map_or(true, |p| i.project_id == p)
                    && profile.map_or(true, |p| i.profile == p)).unwrap_or(false)
            }).map(|(k, _)| k.clone()).collect(),
            Err(_) => return 0,
        };
        for id in &ids {
            let _ = self.close(id);
        }
        ids.len()
    }

    pub fn list(&self) -> Vec<SessionInfo> {
        let mut m = match self.0.lock() { Ok(m) => m, Err(_) => return vec![] };
        let out: Vec<SessionInfo> = m.values().filter_map(|s| s.info.lock().ok().map(|i| i.clone())).collect();
        // ended sessions are reported once more, then forgotten
        m.retain(|_, s| s.info.lock().map(|i| i.state != "ended").unwrap_or(false));
        out
    }
}

#[allow(clippy::too_many_arguments)]
fn session_thread(sink: Sink, id: String, info: Arc<Mutex<SessionInfo>>, writer: SharedWriter,
                  ctl: Receiver<Control>, ready: Sender<Result<(), String>>, cmdline: String, cwd: PathBuf,
                  env: Vec<(String, String)>, mem: Option<usize>, size: (i16, i16)) {
    let job = match Job::new(mem) {
        Ok(j) => j,
        Err(e) => {
            let _ = ready.send(Err(e));
            return;
        }
    };
    let mut cmd = Command::new(&cmdline); // conpty pushes the program verbatim: a NEXUS-built, quoted command line
    cmd.current_dir(&cwd);
    for (k, v) in &env {
        cmd.env(k, v);
    }
    let mut opts = conpty::ProcessOptions::default();
    opts.set_console_size(Some(size));
    let mut proc = match opts.spawn(cmd) {
        Ok(p) => p,
        Err(e) => {
            let _ = ready.send(Err(format!("terminal spawn failed: {e}")));
            return;
        }
    };
    if let Err(e) = job.assign(proc.pid()) {
        drop(proc); // ClosePseudoConsole ends the shell: a session never runs outside its job
        let _ = ready.send(Err(e));
        return;
    }
    let (reader, w) = match (proc.output(), proc.input()) {
        (Ok(r), Ok(w)) => (r, w),
        _ => {
            drop(proc);
            let _ = ready.send(Err("terminal pipes unavailable".into()));
            return;
        }
    };
    if let Ok(mut g) = writer.lock() {
        *g = Some(w);
    }
    let _ = ready.send(Ok(()));

    let (tx, rx) = mpsc::sync_channel::<Vec<u8>>(CHANNEL_DEPTH);
    let reader_thread = thread::spawn(move || read_loop(reader, tx));
    let emitter = {
        let (sink, id) = (sink.clone(), id.clone());
        thread::spawn(move || emit_loop(sink, id, rx))
    };

    let mut exit_code = None;
    loop {
        match ctl.recv_timeout(Duration::from_millis(200)) {
            Ok(Control::Resize(c, r)) => {
                let _ = proc.resize(c, r);
            }
            Ok(Control::Close) | Err(RecvTimeoutError::Disconnected) => break,
            Err(RecvTimeoutError::Timeout) => {
                if !proc.is_alive() {
                    exit_code = proc.wait(Some(0)).ok();
                    break;
                }
            }
        }
    }
    if let Ok(mut i) = info.lock() {
        i.state = "closing".into();
    }
    if let Ok(mut g) = writer.lock() {
        g.take();
    }
    drop(proc); // ClosePseudoConsole on this thread while the reader keeps draining (terminal.md §6.10)
    let _ = reader_thread.join();
    let _ = emitter.join();
    drop(job); // KILL_ON_JOB_CLOSE: anything the session left behind (owned only, D34)
    if let Ok(mut i) = info.lock() {
        i.state = "ended".into();
        i.exit_code = exit_code;
    }
    if exit_code.is_some() {
        sink(TermEvent { session_id: id.clone(), kind: "exit", data: None, exit_code, detail: None });
    }
    sink(TermEvent { session_id: id, kind: "closed", data: None, exit_code, detail: None });
}

fn read_loop(mut reader: conpty::io::PipeReader, tx: SyncSender<Vec<u8>>) {
    let mut buf = vec![0u8; READ_CHUNK];
    loop {
        match reader.read(&mut buf) {
            Ok(0) | Err(_) => break,
            Ok(n) => {
                if tx.send(buf[..n].to_vec()).is_err() {
                    break;
                }
            }
        }
    }
}

fn emit_loop(sink: Sink, id: String, rx: Receiver<Vec<u8>>) {
    let mut carry: Vec<u8> = Vec::new();
    while let Ok(first) = rx.recv() {
        carry.extend_from_slice(&first);
        while carry.len() < EVENT_MAX {
            match rx.try_recv() {
                Ok(more) => carry.extend_from_slice(&more),
                Err(_) => break,
            }
        }
        let cut = utf8_split(&carry);
        if cut > 0 {
            let text = String::from_utf8_lossy(&carry[..cut]).to_string();
            carry.drain(..cut);
            sink(TermEvent { session_id: id.clone(), kind: "data", data: Some(text), exit_code: None, detail: None });
            thread::sleep(EMIT_INTERVAL);
        }
    }
    if !carry.is_empty() {
        let text = String::from_utf8_lossy(&carry).to_string();
        sink(TermEvent { session_id: id, kind: "data", data: Some(text), exit_code: None, detail: None });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ids_sizes_and_tasks_are_validated() {
        let id = random_id().unwrap();
        assert!(valid_session(&id));
        assert_ne!(id, random_id().unwrap());
        assert!(!valid_session("ABC"));
        assert!(!valid_session(&"g".repeat(32)));
        assert!(valid_size(80, 24) && valid_size(20, 5) && valid_size(400, 200));
        assert!(!valid_size(19, 24) && !valid_size(80, 201));
        assert!(valid_task("R4A") && valid_task("t-1.x"));
        assert!(!valid_task("..") && !valid_task("a b") && !valid_task("a\"b") && !valid_task(""));
    }

    #[test]
    fn only_registered_checkouts_inside_the_data_root() {
        assert!(state_path_allowed("\\work\\dcc-auto"));
        assert!(state_path_allowed("\\work\\dcc-auto\\apps"));
        assert!(state_path_allowed("\\projects\\dcc-auto\\worktrees\\wt-r4d"));
        assert!(!state_path_allowed(""));
        assert!(!state_path_allowed("\\work"));
        assert!(!state_path_allowed("\\projects\\dcc-auto\\state"));
        assert!(!state_path_allowed("\\projects\\dcc-auto"));
        assert!(!state_path_allowed("\\projects\\dcc-auto\\worktrees"));
        assert!(!state_path_allowed("\\runtime\\abc"));
        assert!(!state_path_allowed("\\api"));
        assert!(!state_path_allowed("\\bin"));
    }

    #[test]
    fn utf8_is_split_only_at_complete_sequences() {
        let s = "aé€".as_bytes();
        assert_eq!(utf8_split(s), s.len());
        assert_eq!(utf8_split(&s[..2]), 1); // 'a' + first byte of 'é'
        assert_eq!(utf8_split(&[0x61, 0xff, 0x62]), 3); // invalid: emitted lossily, not carried
    }

    #[test]
    fn environment_drops_secrets() {
        std::env::set_var("DEEPSEEK_API_KEY", "x");
        std::env::set_var("DCC_API_TOKEN", "y");
        let env = base_env();
        assert!(!env.iter().any(|(k, _)| k.contains("KEY") || k.contains("TOKEN")));
        assert!(env.iter().any(|(k, v)| k == "TERM" && v == "xterm-256color"));
    }

    #[test]
    fn quoting_refuses_unsafe_paths() {
        assert_eq!(quote(Path::new("C:\\a b\\x.exe")).unwrap(), "\"C:\\a b\\x.exe\"");
        assert!(quote(Path::new("C:\\a\"b")).is_err());
    }

    #[test]
    fn timestamp_is_iso_utc() {
        let t = utc_now();
        assert_eq!(t.len(), 20);
        assert!(t.ends_with('Z') && &t[4..5] == "-" && &t[10..11] == "T");
    }

    fn collector() -> (Sink, Arc<Mutex<Vec<TermEvent>>>) {
        let events: Arc<Mutex<Vec<TermEvent>>> = Arc::new(Mutex::new(vec![]));
        let ev2 = events.clone();
        (Arc::new(move |e| ev2.lock().unwrap().push(e)), events)
    }

    fn ps_spec(cwd: PathBuf) -> Spawn {
        Spawn { cmdline: format!("{} -NoLogo -NoProfile", quote(&powershell()).unwrap()), cwd, env: base_env(),
                mem: None, integrity: "medium", shell: "powershell".into() }
    }

    fn wait_until(events: &Arc<Mutex<Vec<TermEvent>>>, secs: u64, pred: impl Fn(&[TermEvent]) -> bool) -> bool {
        let end = std::time::Instant::now() + Duration::from_secs(secs);
        while std::time::Instant::now() < end {
            if pred(&events.lock().unwrap()) {
                return true;
            }
            thread::sleep(Duration::from_millis(100));
        }
        false
    }

    fn running(pid: u32) -> bool {
        #[link(name = "kernel32")]
        extern "system" {
            fn WaitForSingleObject(h: isize, ms: u32) -> u32;
        }
        unsafe {
            let h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | 0x0010_0000, 0, pid); // + SYNCHRONIZE
            if h == 0 {
                return false;
            }
            let r = WaitForSingleObject(h, 0);
            CloseHandle(h);
            r == 0x102 // WAIT_TIMEOUT: still running
        }
    }

    fn all_text(e: &[TermEvent]) -> String {
        e.iter().filter_map(|x| x.data.clone()).collect()
    }

    /// Native qualification (APPR4 §1): a real ConPTY session with PowerShell. Output arrives, input reaches the
    /// shell, resize works, the shell's exit code is reported, and a descendant the shell started (a long ping) is
    /// ended by the session's job on close, without TerminateProcess on the shell.
    #[test]
    fn real_conpty_session_runs_and_cleans_up() {
        let dir = std::env::temp_dir().join(format!("nexus-term-{}", random_id().unwrap()));
        std::fs::create_dir_all(&dir).unwrap();
        let (sink, events) = collector();
        let t = Terminals::default();
        let req = OpenRequest { project_id: "test-proj".into(), task_id: None, profile: "owner".into(), cols: 100, rows: 30 };
        let info = t.start(sink, req, ps_spec(dir.clone())).unwrap();
        let sid = info.session_id.clone();
        assert_eq!(info.state, "running");
        assert_eq!(info.integrity, "medium");
        t.resize(&sid, 120, 40).unwrap();
        t.write(&sid, "Write-Output ('NEXUS' + '-OK-' + 6*7)\r").unwrap();
        assert!(wait_until(&events, 30, |e| all_text(e).contains("NEXUS-OK-42")),
                "no shell output: {:?}", all_text(&events.lock().unwrap()));
        let marker = dir.join("child.pid");
        let ping = system_root().join("System32").join("PING.EXE");
        t.write(&sid, &format!("$p = Start-Process -PassThru -WindowStyle Hidden '{}' '-t 127.0.0.1'; [IO.File]::WriteAllText('{}', [string]$p.Id)\r",
                               ping.display(), marker.display())).unwrap();
        let end = std::time::Instant::now() + Duration::from_secs(30);
        while std::time::Instant::now() < end && std::fs::read_to_string(&marker).map(|s| s.trim().is_empty()).unwrap_or(true) {
            thread::sleep(Duration::from_millis(100));
        }
        let child: u32 = std::fs::read_to_string(&marker).unwrap().trim().parse().unwrap();
        assert!(running(child), "the descendant runs while the session is open");
        t.write(&sid, "exit 3\r").unwrap();
        assert!(wait_until(&events, 30, |e| e.iter().any(|x| x.kind == "closed")), "session did not close");
        let evs = events.lock().unwrap().clone();
        assert!(evs.iter().any(|x| x.kind == "exit" && x.exit_code == Some(3)), "exit code not reported");
        thread::sleep(Duration::from_millis(500));
        assert!(!running(child), "the session's job must end what the shell left behind");
        let listed = t.list();
        assert!(listed.iter().any(|i| i.session_id == sid && i.state == "ended" && i.exit_code == Some(3)));
        assert!(t.write(&sid, "x").is_err());
        t.close(&sid).unwrap(); // idempotent
        let _ = std::fs::remove_dir_all(&dir);
    }

    /// Closed by the owner (or emergency stop), not by the shell exiting: writer dropped, console closed, ended.
    #[test]
    fn real_conpty_session_closes_on_request() {
        let (sink, events) = collector();
        let t = Terminals::default();
        let req = OpenRequest { project_id: "test-proj".into(), task_id: None, profile: "owner".into(), cols: 80, rows: 24 };
        let sid = t.start(sink, req, ps_spec(std::env::temp_dir())).unwrap().session_id;
        thread::sleep(Duration::from_millis(1500));
        assert_eq!(t.close_where(Some("other-proj"), None), 0);
        assert_eq!(t.close_where(Some("test-proj"), Some("task-low")), 0);
        assert_eq!(t.close_where(Some("test-proj"), Some("owner")), 1);
        assert!(wait_until(&events, 30, |e| e.iter().any(|x| x.kind == "closed" && x.session_id == sid)));
    }

    #[test]
    fn job_is_created_with_kill_on_close() {
        let j = Job::new(Some(1 << 30)).unwrap();
        assert!(j.0 != 0);
    }
}
