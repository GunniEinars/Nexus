"""DCC activation: register projects, manage immutable runtime snapshots and per-project supervisors (DCC-A0).

One centrally maintained runtime, explicitly isolated project state (DECISIONS D16). Nothing is copied into a
managed project's repository.

Data root: ``DCC_DATA_ROOT`` or ``%USERPROFILE%/.dcc`` (D18)::

  projects/<id>/project.json         identity: id, canonical repo root, root commit, base branch, runtime pin
  projects/<id>/command_center.json  installation config read by orch.py (generated once, then owner-edited)
  projects/<id>/state/               orch state (tasks, events, runs, prompts, locks of this project)
  projects/<id>/worktrees/           task worktrees (outside the managed repository)
  projects/<id>/supervisor-console.log   stdout/stderr of the detached supervisor
  runtime/<commit12>/                immutable runtime snapshot (git archive of a commit) + MANIFEST.json
  runtime/current.json               the promoted snapshot used by `supervisor start` by default

Commands (``python src/command_center/dcc.py ...``)::

  probe                                       find worker/architect CLIs and their versions (no model calls)
  project init --id ID --repo PATH [...]      register a git repository (idempotent; refuses conflicts)
  project list | show ID
  runtime snapshot [--source DIR] [--ref REF] create runtime/<commit12> from a commit (never from a dirty tree)
  runtime verify COMMIT | list
  runtime promote COMMIT [--skip-tests REASON]  run the snapshot's own test suite, then make it current
  supervisor start ID [--runtime COMMIT|current|dev] [--wait S]   detached, readiness-checked, no duplicates
  supervisor stop ID [--wait S] | status ID
  orch ID ARGS...                             run orch.py of the project's runtime with the project's config

Safety: never terminates processes (D1); refuses to start supervisors or change runtimes from inside a managed
worker (``ADCC_TASK_ID`` set), which prevents recursive orchestration (D17).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE_ROOT = HERE.parents[1]  # the development checkout this file belongs to
SNAPSHOT_PATHS = ["src", "privacy", "templates", "config", "tests", "pyproject.toml"]
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def data_root() -> Path:
    """DCC_DATA_ROOT, else %USERPROFILE%/.dcc. Not %LOCALAPPDATA%: the Microsoft Store Python silently
    redirects writes there into its package LocalCache, invisible to other processes (DECISIONS D18)."""
    v = os.environ.get("DCC_DATA_ROOT")
    return (Path(v) if v else Path.home() / ".dcc").resolve()


def git(*args: str, cwd: Path | str | None = None, check: bool = True) -> str:
    r = subprocess.run(["git", *args], cwd=str(cwd) if cwd else None, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {r.stderr.strip()[:300]}")
    return r.stdout.strip()


def refuse_inside_worker(action: str) -> None:
    if os.environ.get("ADCC_TASK_ID"):
        raise SystemExit(f"refusing to {action} from inside managed task {os.environ['ADCC_TASK_ID']} (D17)")
    if os.environ.get("ADCC_ROLE") == "principal":
        raise SystemExit(f"refusing to {action} from a managed principal session; the owner controls it (D21)")


def read_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def write_json(p: Path, data: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, p)


# ------------------------------------------------------------------------------------------ probe
def _version(cmd: list[str]) -> str | None:
    try:
        r = subprocess.run([*cmd, "--version"], capture_output=True, text=True, timeout=60,
                           creationflags=0x08000000)
    except (OSError, subprocess.TimeoutExpired):
        return None
    out = (r.stdout or "").strip().splitlines()
    return out[0] if r.returncode == 0 and out else None


def find_cli(name: str) -> list[str]:
    """Auto-selectable executables for a CLI on THIS computer (D59): PATH first, then the locations in
    config/discovery.json and the owner's <data root>/config.json "discovery" additions. Script shims are never
    auto-selected."""
    import host
    rule = host.load_rules(data_root()).get(name, {"which": [name], "patterns": []})
    return [c["path"] for c in host.candidates(rule) if c["auto_select"]]


def probe() -> dict:
    res = {}
    for name in ("claude", "kilo"):
        cands = find_cli(name)
        res[name] = [{"path": c, "version": _version([c])} for c in cands]
    res["git"] = _version(["git"])
    res["python"] = sys.executable
    return res


# ------------------------------------------------------------------------------------------ projects
def project_dir(pid: str) -> Path:
    return data_root() / "projects" / pid


def load_project(pid: str) -> dict:
    p = project_dir(pid) / "project.json"
    if not p.is_file():
        raise SystemExit(f"unknown project {pid!r} (no {p})")
    return read_json(p)


def all_projects(include_archived: bool = False) -> list[dict]:
    root = data_root() / "projects"
    out = [read_json(p) for p in sorted(root.glob("*/project.json"))] if root.is_dir() else []
    return out if include_archived else [p for p in out if not p.get("archived")]


def global_config() -> dict:
    p = data_root() / "config.json"
    return read_json(p) if p.is_file() else {}


def check_authorized(repo: Path) -> None:
    """D40: when `authorized_roots` is configured in <data root>/config.json, a repository outside them is refused.
    The data root itself is never a valid repository location."""
    if os.path.normcase(str(repo)).startswith(os.path.normcase(str(data_root()))):
        raise SystemExit("repository may not live inside the DCC data root")
    roots = [Path(r).resolve() for r in global_config().get("authorized_roots") or []]
    if roots and not any(os.path.normcase(str(repo)).startswith(os.path.normcase(str(r)) + os.sep) or
                         os.path.normcase(str(repo)) == os.path.normcase(str(r)) for r in roots):
        raise SystemExit(f"repository is outside the authorized roots {[str(r) for r in roots]}")


def project_archive(pid_: str, archived: bool) -> dict:
    """Remove a project from (or restore it to) the active registry. Never deletes repositories, branches,
    worktrees, state or evidence (Mission 04 §5)."""
    refuse_inside_worker("archive a project")
    pfile = project_dir(pid_) / "project.json"
    if not pfile.is_file():
        raise SystemExit(f"unknown project {pid_!r}")
    if archived and supervisor_info(pid_)["running"]:
        raise SystemExit("stop the project's supervisor before archiving it")
    proj = read_json(pfile)
    proj["archived"] = archived
    proj["archived_at" if archived else "restored_at"] = now()
    write_json(pfile, proj)
    return proj


def canonical_repo(path: str) -> Path:
    p = Path(path).resolve()
    if not p.is_dir():
        raise SystemExit(f"repository path does not exist: {p}")
    top = git("rev-parse", "--show-toplevel", cwd=p, check=False)
    if not top:
        raise SystemExit(f"not a git repository: {p}")
    return Path(top).resolve()


def project_validate(repo_path: str, pid_: str | None = None) -> dict:
    """Non-mutating onboarding check (D42): every registration precondition of `project init`, reported as a list of
    named checks instead of the first failure, plus the values a registration would use. Never writes anything."""
    checks: list[dict] = []

    def check(name: str, fn):
        try:
            detail = fn()
            checks.append({"name": name, "ok": True, "detail": detail})
            return True
        except SystemExit as e:
            checks.append({"name": name, "ok": False, "detail": str(e)})
            return False

    out: dict = {"repo": None, "base_branch": None, "suggested_id": None, "checks": checks}
    repo_box: list[Path] = []
    if check("repository", lambda: (repo_box.append(canonical_repo(repo_path)), f"git repository at {repo_box[0]}")[1]):
        repo = repo_box[0]
        out["repo"] = str(repo)
        roots = global_config().get("authorized_roots") or []
        check("authorized root", lambda: (check_authorized(repo),
              "inside an authorized root" if roots else "no authorized roots configured; any local repository is allowed")[1])

        def commits():
            rc = git("rev-list", "--max-parents=0", "HEAD", cwd=repo, check=False).splitlines()
            if not rc:
                raise SystemExit("repository has no commits")
            return "has commits"
        check("history", commits)
        out["base_branch"] = git("rev-parse", "--abbrev-ref", "HEAD", cwd=repo, check=False) or None
        dirty = git("status", "--porcelain", cwd=repo, check=False)
        checks.append({"name": "working tree", "ok": True,
                       "detail": "clean" if not dirty else f"{len(dirty.splitlines())} uncommitted change(s); workers branch from committed history only"})
        suggestion = re.sub(r"[^a-z0-9-]+", "-", repo.name.lower()).strip("-")[:40] or "project"
        if not suggestion[0].isalnum():
            suggestion = "p" + suggestion
        out["suggested_id"] = suggestion[:40]

        def unique():
            for other in all_projects(include_archived=True):
                same = os.path.normcase(other["repo"]) == os.path.normcase(str(repo))
                if same and other["id"] != pid_:
                    raise SystemExit(f"repository already registered as project {other['id']!r}")
                if pid_ and other["id"] == pid_ and not same:
                    raise SystemExit(f"project id {pid_!r} is already registered for another repository")
            return "not registered yet" if not pid_ or not (project_dir(pid_) / "project.json").is_file() else "already registered (re-activation is idempotent)"
        check("registry", unique)
    if pid_ is not None:
        check("project id", lambda: "valid" if ID_RE.match(pid_) else (_ for _ in ()).throw(
            SystemExit("2-40 chars, lower-case letters, digits and '-', starting alphanumeric")))
    out["ok"] = all(c["ok"] for c in checks)
    return out


def render_template(name: str, values: dict) -> str:
    text = (HERE.parents[1] / "templates" / "prompts" / name).read_text(encoding="utf-8")
    for k, v in values.items():
        text = text.replace("{" + k + "}", v)
    return text


def _adopted_agent_python() -> str | None:
    """The newest provisioned dedicated agent runtime (D83) under ~/.nexus-tools/python, by version folder name."""
    sys.path.insert(0, str(HERE))
    import agentpython
    root = agentpython.tools_root()
    vers = sorted((p.name for p in root.glob("*") if (p / agentpython.MANIFEST).is_file()),
                  key=lambda v: [int(x) if x.isdigit() else x for x in re.split(r"[.]", v)]) if root.is_dir() else []
    return vers[-1] if vers else None


def project_init(ns: argparse.Namespace) -> dict:
    refuse_inside_worker("register a project")
    if not ID_RE.match(ns.id):
        raise SystemExit("project id: 2-40 chars, lower-case letters, digits and '-', starting alphanumeric")
    repo = canonical_repo(ns.repo)
    check_authorized(repo)
    root_commit = git("rev-list", "--max-parents=0", "HEAD", cwd=repo, check=False).splitlines()
    if not root_commit:
        raise SystemExit(f"repository has no commits: {repo}")
    for other in all_projects(include_archived=True):
        same_repo = os.path.normcase(other["repo"]) == os.path.normcase(str(repo))
        if other["id"] == ns.id and not same_repo:
            raise SystemExit(f"project id {ns.id!r} is already registered for {other['repo']}")
        if same_repo and other["id"] != ns.id:
            raise SystemExit(f"repository already registered as project {other['id']!r}")
    pdir = project_dir(ns.id)
    pfile = pdir / "project.json"
    if pfile.is_file():  # idempotent re-activation: never overwrite owner-edited configuration
        proj = read_json(pfile)
        print(f"project {ns.id} already registered ({proj['repo']}); configuration left unchanged")
        return proj
    base = ns.base or git("rev-parse", "--abbrev-ref", "HEAD", cwd=repo)
    worker = [ns.worker_command] if ns.worker_command else (find_cli("kilo")[:1])
    architect = [ns.architect_command] if ns.architect_command else (find_cli("claude")[:1])
    if not worker or not architect:
        raise SystemExit("worker/architect CLI not found; pass --worker-command/--architect-command")
    proj = {"schema": 1, "id": ns.id, "name": ns.name or ns.id, "repo": str(repo), "root_commit": root_commit[0],
            "base_branch": base, "created": now(), "runtime": None}
    cfg = {
        "_comment": f"Generated by dcc project init for {ns.id}; edit freely (dcc never overwrites it).",
        "root": ".", "state_dir": "state", "repo": str(repo), "base_branch": base,
        "worktree_parent": "worktrees", "worktree_prefix": "wt-", "main_checkout": str(repo),
        "python": sys.executable, "worker_command": worker, "architect_command": architect,
        "set_cargo_target_dir": bool(ns.cargo), "event_store": True, "project_id": ns.id, "scheduler_authority": "sqlite",
        "runtime": {"model": ns.worker_model, "architect_model": ns.architect_model, "max_workers": ns.max_workers,
                    "auto_architect": False, "architect_extra_args": ["--strict-mcp-config"],
                    "enforce_write_scopes": True, "architect_stream_input": True,
                    "task_timeout_seconds": 14400, "stall_seconds": 1200,
                    "auth_route": {"claude": {"auth": "subscription"},
                                   "kilo": {"providers": [ns.worker_model.split("/", 1)[0]]}},
                    # D138 (H1.2): every new project's workers run at Low unless the owner chooses mode0
                    "security_profile": ns.security_profile,
                    **({"agent_python": _adopted_agent_python()} if _adopted_agent_python() else {})},
    }
    values = {"PROJECT_NAME": proj["name"], "PROJECT_ID": ns.id, "REPO": repo.as_posix(), "BASE_BRANCH": base,
              "ORCH_CMD": f'python "{(data_root() / "bin" / "dcc.py").as_posix()}" orch {ns.id}',
              "STATE": (pdir / "state").as_posix()}
    (pdir / "state" / "prompts").mkdir(parents=True, exist_ok=True)
    (pdir / "worktrees").mkdir(parents=True, exist_ok=True)
    (pdir / "state" / "prompts" / "_preamble.md").write_text(render_template("generic_preamble.md", values), encoding="utf-8")
    (pdir / "state" / "architect_prompt.md").write_text(render_template("generic_architect_prompt.md", values), encoding="utf-8")
    write_json(pdir / "command_center.json", cfg)
    write_json(pfile, proj)  # written last: its presence means the activation completed
    print(f"registered project {ns.id}: repo {repo} base {base} state {pdir / 'state'}")
    return proj


# ------------------------------------------------------------------------------------------ runtimes
def runtime_root() -> Path:
    return data_root() / "runtime"


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _file_hashes(d: Path) -> dict:
    return {p.relative_to(d).as_posix(): _sha256(p) for p in sorted(d.rglob("*"))
            if p.is_file() and p.name != "MANIFEST.json" and "__pycache__" not in p.parts}


def rename_dir_retry(src: Path, dest: Path, seconds: float = 30.0) -> None:
    """Rename a freshly written directory. On Windows a scanner (antivirus, indexer) briefly holding handles on new
    files makes the rename fail with WinError 5/32; retry with backoff instead of failing (DECISIONS D30)."""
    end, delay = time.time() + seconds, 0.1
    while True:
        try:
            os.replace(src, dest)
            return
        except PermissionError:
            if time.time() >= end:
                raise
            time.sleep(delay)
            delay = min(delay * 2, 2.0)


def runtime_snapshot(source: Path, ref: str) -> Path:
    refuse_inside_worker("create a runtime snapshot")
    commit = git("rev-parse", "--verify", f"{ref}^{{commit}}", cwd=source)
    dest = runtime_root() / commit[:12]
    if dest.exists():
        print(f"runtime {commit[:12]} already exists (snapshots are immutable)")
        return dest
    tracked = [p for p in SNAPSHOT_PATHS if git("ls-tree", "--name-only", commit, p, cwd=source)]
    data = subprocess.run(["git", "archive", "--format=tar", commit, *tracked], cwd=str(source),
                          capture_output=True, check=True).stdout
    tmp = runtime_root() / f".{commit[:12]}.tmp-{os.getpid()}"
    tmp.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(tmp, filter="data")
    manifest = {"schema": 1, "commit": commit, "ref": ref, "source": str(source), "created": now(),
                "files": _file_hashes(tmp), "promotions": []}
    write_json(tmp / "MANIFEST.json", manifest)
    rename_dir_retry(tmp, dest)
    print(f"runtime snapshot {commit[:12]} created ({len(manifest['files'])} files)")
    return dest


def resolve_runtime_id(rid: str) -> str:
    """A runtime id or any unique prefix of one (at least 4 characters). D135: only lowercase hex is an id; a path-like
    value (`cc6d0ac2077c/` from a directory listing, 2026-12-08) was accepted because the manifest path still
    resolved, and was written into current.json."""
    if not re.fullmatch(r"[0-9a-f]{4,40}", rid or ""):
        raise SystemExit(f"invalid runtime id {rid!r}: lowercase hex only")
    if (runtime_root() / rid / "MANIFEST.json").is_file():
        return rid
    hits = [p.parent.name for p in runtime_root().glob("*/MANIFEST.json") if p.parent.name.startswith(rid)] \
        if len(rid) >= 4 and runtime_root().is_dir() else []
    if len(hits) != 1:
        raise SystemExit(f"unknown runtime {rid!r}" if not hits else f"ambiguous runtime prefix {rid!r}: {hits}")
    return hits[0]


def runtime_verify(rid: str) -> Path:
    rid = resolve_runtime_id(rid)
    d = runtime_root() / rid
    m = d / "MANIFEST.json"
    if not m.is_file():
        raise SystemExit(f"unknown runtime {rid!r}")
    want = read_json(m)["files"]
    have = _file_hashes(d)
    if want != have:
        changed = sorted(k for k in set(want) | set(have) if want.get(k) != have.get(k))
        raise SystemExit(f"runtime {rid} does not match its manifest: {changed[:10]}")
    return d


def runtime_current() -> str | None:
    c = runtime_root() / "current.json"
    return read_json(c)["runtime"] if c.is_file() else None


#: D203: the promotion suite and the gate's pytest run in one mode, the mode of the updater's promotion: the service
#: interpreter's pythonw, no console (DETACHED_PROCESS, which D201 keeps), stdin NUL, output captured. The gate ran
#: pytest under python.exe with a console, so a green gate did not predict the promotion (17 Dec: gate green, the
#: install refused with 661 WinError 6 failures that only a console-less suite shows).
SUITE_FLAGS = 0x00000008 if sys.platform == "win32" else 0


def suite_argv(*pytest_args: str) -> list[str]:
    pyw = Path(sys.executable).with_name("pythonw.exe")
    return [str(pyw if pyw.is_file() else sys.executable), "-m", "pytest", *pytest_args]


def runtime_promote(rid: str, skip_tests: str | None) -> None:
    refuse_inside_worker("promote a runtime")
    rid = resolve_runtime_id(rid)
    d = runtime_verify(rid)
    rec = {"time": now(), "runtime": rid}
    if skip_tests:
        rec["tests"] = f"skipped: {skip_tests}"
    else:
        sys.path.insert(0, str(HERE))
        import hostlane  # D144: the promotion suite is a heavy job; never alongside a gate or another promotion
        taken, why = hostlane.acquire(data_root(), f"promote {rid}", f"promotion tests of runtime {rid}")
        if not taken:
            raise SystemExit(f"runtime {rid} not promoted: {why}")
        env = _clean_env()
        site = Path(sys.executable).parent.parent / f"{Path(sys.executable).parent.name}-test"
        env.pop("PYTHONPATH", None)  # never inherit the caller's (14 Dec: an inherited PYTHONPATH hid pytest)
        if site.is_dir():  # the service interpreter's test site (pytest), as gates
            env.update(PYTHONPATH=str(site), PYTHONNOUSERSITE="1")
        env["NEXUS_IN_HOST_LANE"] = "1"
        t0 = time.time()
        try:
            r = subprocess.run(suite_argv("-q"), cwd=str(d), capture_output=True, text=True, env=env,
                               stdin=subprocess.DEVNULL, creationflags=SUITE_FLAGS)
        finally:
            hostlane.release(data_root(), f"promote {rid}")
        tail = (r.stdout.strip().splitlines() or [""])[-1]
        log = runtime_root() / "promotion-logs" / f"{rid}-{datetime.now().strftime('%Y%m%dT%H%M%S')}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(r.stdout + "\n--- stderr ---\n" + r.stderr, encoding="utf-8")
        rec.update(tests=tail, tests_exit=r.returncode, tests_seconds=round(time.time() - t0, 1), log=str(log))
        shutil.rmtree(d / ".pytest_cache", ignore_errors=True)
        for pc in list(d.rglob("__pycache__")):
            shutil.rmtree(pc, ignore_errors=True)
        if r.returncode != 0:
            with open(runtime_root() / "promotions.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({**rec, "promoted": False}) + "\n")
            raise SystemExit(f"runtime {rid} not promoted: tests failed ({tail}); log {log}")
    write_json(runtime_root() / "current.json", {"runtime": rid, "promoted": rec["time"], "evidence": rec})
    install_launcher()
    hist = runtime_root() / "promotions.jsonl"
    with open(hist, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    print(f"runtime {rid} promoted ({rec['tests']})")


LAUNCHER = '''"""Stable DCC command: runs dcc.py of the promoted runtime (generated by `dcc runtime promote`; D21)."""
import json, os, subprocess, sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
rid = json.loads((root / "runtime" / "current.json").read_text(encoding="utf-8"))["runtime"]
env = dict(os.environ, DCC_DATA_ROOT=str(root))
kw = {}
if os.name == "nt":  # D93: with no console at all the child would open a VISIBLE one. GetConsoleOutputCP is 0 only
    import ctypes    # then (a hidden CREATE_NO_WINDOW console has no window handle but does have a code page)
    if not ctypes.windll.kernel32.GetConsoleOutputCP():
        kw["creationflags"] = 0x08000000  # CREATE_NO_WINDOW; keep the caller's pipes/files as the std handles
        kw.update({n: s for n, s in (("stdin", sys.stdin), ("stdout", sys.stdout), ("stderr", sys.stderr)) if s})
sys.exit(subprocess.call([sys.executable, str(root / "runtime" / rid / "src" / "command_center" / "dcc.py"), *sys.argv[1:]], env=env, **kw))
'''


# ------------------------------------------------------------------ CP4: Update NEXUS / Roll back (nexusupdate.py)
def provider_balance(root: Path) -> dict:
    """G7: DeepSeek's balance answer fetched with the owner's stored key (credstore, DPAPI) and written, without the
    key, to `<data root>/providers/deepseek-balance.json` for the API to serve (R22GO: the API never loads keys)."""
    sys.path.insert(0, str(HERE))
    import credstore
    import deepseek_balance
    import urllib.error
    import urllib.request

    def http_get(url, headers, timeout_s):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout_s) as r:
                return r.status, r.read(65536).decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            return exc.code, ""
    out = deepseek_balance.fetch(lambda: credstore.get_secret(root, "deepseek"), http_get,
                                 lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    f = root / "providers" / "deepseek-balance.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(out), encoding="utf-8")
    os.replace(tmp, f)
    return out


def provider_model_probe(root: Path, model: str = "deepseek-flash", post=None) -> dict:
    """D193: which concrete model answers the workers' DeepSeek alias. One chat request (one output token) with the
    owner's stored key, made here in the launcher (never the API process, R22GO); only the model name DeepSeek
    reports and its fingerprint are kept, in `<data root>/providers/deepseek-model.json`. The key never enters the
    result, the file or an error message."""
    sys.path.insert(0, str(HERE))
    import credstore
    out = {"requested": model, "answered_model": None, "system_fingerprint": None,
           "checked_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "error": None}
    try:
        key = credstore.get_secret(root, "deepseek")
    except (OSError, ValueError):
        key = None
    if not key:
        out["error"] = "No DeepSeek key is set up"
    else:
        body = json.dumps({"model": model, "max_tokens": 1, "messages": [{"role": "user", "content": "Reply OK."}]})
        if post is None:
            import urllib.error
            import urllib.request

            def post(url, data, headers):
                try:
                    req = urllib.request.Request(url, data=data.encode("utf-8"), headers=headers, method="POST")
                    with urllib.request.urlopen(req, timeout=30) as r:
                        return r.status, r.read(65536).decode("utf-8", "replace")
                except urllib.error.HTTPError as exc:
                    return exc.code, ""
        try:
            status, text = post("https://api.deepseek.com/chat/completions", body,
                                {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            ans = json.loads(text) if status == 200 else {}
            out["answered_model"] = ans.get("model") if isinstance(ans.get("model"), str) else None
            out["system_fingerprint"] = ans.get("system_fingerprint") if isinstance(ans.get("system_fingerprint"), str) else None
            if status != 200:
                out["error"] = f"DeepSeek answered HTTP {status}"
        except Exception:  # noqa: BLE001 - never echo an exception that could carry the key
            out["error"] = "The DeepSeek model check could not reach DeepSeek"
    f = root / "providers" / "deepseek-model.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(out), encoding="utf-8")
    os.replace(tmp, f)
    return out


def nexus_source() -> Path:
    """The canonical NEXUS checkout updates come from: `<data root>/config.json` `nexus_source`, else the source the
    promoted runtime was snapshotted from, else this file's own checkout."""
    cfg = data_root() / "config.json"
    v = read_json(cfg).get("nexus_source") if cfg.is_file() else None
    if not v and runtime_current():
        m = runtime_root() / runtime_current() / "MANIFEST.json"
        v = read_json(m).get("source") if m.is_file() else None
    p = Path(v) if v else SOURCE_ROOT
    if not (p / ".git").exists():
        raise SystemExit(f"the NEXUS source folder {p} is not a Git checkout")
    return p


def _version_of(source: Path, ref: str) -> tuple[str, str]:
    sys.path.insert(0, str(HERE))
    import nexusupdate
    commit = git("rev-parse", "--verify", f"{ref}^{{commit}}", cwd=source)
    when, subject = git("log", "-1", "--format=%cI%x1f%s", commit, cwd=source).split("\x1f", 1)
    return commit, nexusupdate.version_label(when, subject)


def _launcher(*args: str, timeout: float = 300) -> subprocess.CompletedProcess:
    return subprocess.run([service_python(), str(install_launcher()), *args], env=_clean_env(), capture_output=True,
                          text=True, timeout=timeout, creationflags=0x08000000 if sys.platform == "win32" else 0)


def _restart_services(ctx: dict) -> str:
    """keeper off -> each running supervisor stopped and started on the promoted runtime -> API restarted -> keeper
    back to its previous state. Workers keep running (supervisor stop never terminates them)."""
    sys.path.insert(0, str(HERE))
    import nexusupdate
    # D195: the intent to bring the keeper back survives a hard kill of this step (15 Dec: an interrupted rollback
    # left the keeper disabled for a day, because `finally` never ran and later restarts saw it as "off by owner").
    marker = keeper_dir() / "restore-after-restart"
    keeper_was = (keeper_dir() / "enabled").exists() or marker.exists()
    if keeper_was:
        keeper_dir().mkdir(parents=True, exist_ok=True)
        marker.write_text(now(), encoding="utf-8")
        _launcher("keeper", "disable")
    restarted, failed = [], []
    try:
        for p in all_projects():
            if not supervisor_info(p["id"]).get("running"):
                continue
            stop = _launcher("supervisor", "stop", p["id"])
            start = _launcher("supervisor", "start", p["id"]) if stop.returncode == 0 else stop
            (restarted if start.returncode == 0 else failed).append(p["id"])
        _launcher("api", "stop")
        nexusupdate.wait_until(lambda: not (data_root() / "api" / "endpoint.json").is_file(), 20)
        api = _launcher("api", "start")
        if api.returncode != 0:
            failed.append("local API")
    finally:
        if keeper_was:
            if _launcher("keeper", "enable").returncode == 0:
                marker.unlink(missing_ok=True)
    if failed:
        raise nexusupdate.StepFailed(f"Could not restart: {', '.join(failed)}")
    return f"{len(restarted)} project service(s) and the local API restarted"


def _build_app(src: Path, ctx: dict) -> Path:
    """vite build + cargo build --release of the desktop app at the approved commit, under the host heavy lane.
    In the source checkout when it sits on that commit with a clean tree; otherwise in a temporary worktree that
    borrows the checkout's node_modules through a junction (only when package-lock.json is identical)."""
    sys.path.insert(0, str(HERE))
    import nexusupdate
    commit = ctx["commit"]
    if git("rev-parse", "HEAD", cwd=src) == commit and not git("status", "--porcelain", cwd=src).strip():
        return _build_app_in(src, commit)
    tmp_wt = data_root() / "build" / f"src-{commit[:12]}"
    junction = tmp_wt / "apps" / "desktop" / "node_modules"
    _drop_build_worktree(src, tmp_wt, junction)
    tmp_wt.parent.mkdir(parents=True, exist_ok=True)
    git("worktree", "add", "--detach", str(tmp_wt), commit, cwd=src)
    try:
        lock_src, lock_new = (p / "apps" / "desktop" / "package-lock.json" for p in (src, tmp_wt))
        if not (src / "apps" / "desktop" / "node_modules").is_dir() or                 lock_src.read_bytes() != lock_new.read_bytes():
            raise nexusupdate.Skipped("The app was not rebuilt: its dependencies changed since the last local "
                                      "install. The current app keeps working with the new version.")
        subprocess.run(["cmd", "/c", "mklink", "/J", str(junction), str(src / "apps" / "desktop" / "node_modules")],
                       capture_output=True, check=True, creationflags=0x08000000)
        return _build_app_in(tmp_wt, commit)
    finally:
        _drop_build_worktree(src, tmp_wt, junction)


def _drop_build_worktree(src: Path, tmp_wt: Path, junction: Path) -> None:
    if junction.exists() or os.path.islink(junction):
        os.rmdir(junction)  # removes the junction itself, never the node_modules it points to
    if tmp_wt.exists():
        subprocess.run(["git", "worktree", "remove", "--force", str(tmp_wt)], cwd=str(src), capture_output=True)
        shutil.rmtree(tmp_wt, ignore_errors=True)
    subprocess.run(["git", "worktree", "prune"], cwd=str(src), capture_output=True)


def _build_app_in(work: Path, commit: str) -> Path:
    sys.path.insert(0, str(HERE))
    import hostlane
    import nexusupdate
    root = data_root()
    who = f"update build {commit[:12]}"
    if not nexusupdate.wait_until(lambda: hostlane.acquire(root, who, "build the NEXUS desktop app")[0], 1800, 10):
        raise nexusupdate.StepFailed("Another long NEXUS job kept running for 30 minutes; the app was not rebuilt.")
    try:
        import appinstall
        (root / "build").mkdir(parents=True, exist_ok=True)
        appinstall.protect(root / "build")  # SIGN 4: a Low process cannot swap the built program before install
        desktop = work / "apps" / "desktop"
        env = dict(os.environ)
        extra = [str(p) for p in (Path.home() / ".cargo" / "bin", Path("C:/msys64/mingw64/bin")) if p.is_dir()]
        env["PATH"] = os.pathsep.join(extra + [env.get("PATH", "")])
        env["CARGO_TARGET_DIR"] = str(root / "build" / "cargo-target")  # incremental across updates
        # resolve against the build's own PATH: a bare name is looked up on this process's PATH, which may lack
        # ~/.cargo/bin (the first real update, 2026-12-09, failed here with FileNotFoundError)
        npx, cargo = (shutil.which(n, path=env["PATH"]) for n in ("npx", "cargo"))
        if not npx or not cargo:
            raise nexusupdate.StepFailed(f"The app build tools were not found ({'npx' if not npx else 'cargo'}).")
        for argv, cwd in (([npx, "vite", "build"], desktop), ([cargo, "build", "--release"], desktop / "src-tauri")):
            r = subprocess.run(argv, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=3600,
                               creationflags=0x08000000 if sys.platform == "win32" else 0)
            if r.returncode != 0:
                log = root / "update" / f"build-{commit[:12]}.log"
                log.parent.mkdir(parents=True, exist_ok=True)
                log.write_text(r.stdout + "\n--- stderr ---\n" + r.stderr, encoding="utf-8")
                raise nexusupdate.StepFailed(f"Building the app failed ({argv[1]}); details in {log.name}.")
        exe = root / "build" / "cargo-target" / "release" / "dcc-desktop.exe"
        if not exe.is_file():
            raise nexusupdate.StepFailed("The app build produced no program file.")
        return exe
    finally:
        hostlane.release(root, who)


def update_steps(action: str):
    """The real steps for nexusupdate.run (CP4)."""
    sys.path.insert(0, str(HERE))
    import nexusupdate as nu
    root = data_root()

    def check(ctx):
        ctx["from_runtime"] = runtime_current()
        if action == "update":
            src = ctx["source"] = nexus_source()
            ctx["commit"], ctx["label"] = _version_of(src, "main")
            if ctx["commit"][:12] == runtime_current():
                raise nu.StepFailed("NEXUS is already up to date.")
            return ctx["label"]
        hist = runtime_root() / "promotions.jsonl"
        recs = [json.loads(x) for x in hist.read_text(encoding="utf-8").splitlines() if x.strip()] \
            if hist.is_file() else []
        prev = nu.previous_runtime(recs, runtime_current())
        if not prev:
            raise nu.StepFailed("There is no earlier version to go back to.")
        ctx["commit12"], ctx["prev"] = prev["runtime"], prev
        try:
            ctx["label"] = _version_of(nexus_source(), prev["runtime"])[1]
        except (SystemExit, subprocess.CalledProcessError):
            ctx["label"] = nu.version_label(prev.get("time"), None)
        return ctx["label"]

    def gate(ctx):
        ev = nu.gate_evidence(root, ctx["commit"])
        if ev:
            return f"Already passed on {nu.version_label(ev.get('ended'), None)}"
        src = ctx["source"]
        if git("rev-parse", "HEAD", cwd=src) != ctx["commit"] or git("status", "--porcelain", cwd=src).strip():
            raise nu.StepFailed("This version has not been tested yet, and the NEXUS source folder is busy with "
                                "other work, so it cannot be tested now.")
        code, rec = gate_run(src, None, None, 30)
        if code != 0 or rec.get("verdict") != "passed":
            raise nu.StepFailed(f"The tests did not pass ({rec.get('verdict', 'failed')}).")
        return "All tests passed"

    def snapshot(ctx):
        runtime_snapshot(ctx["source"], ctx["commit"])

    def promote(ctx):
        """The promotion suite needs the host heavy lane; another NEXUS job holding it is a reason to wait (up to
        45 minutes), not to fail (found 2026-12-10: a dcc-auto merge gate held it and the update gave up at once)."""
        deadline = time.time() + 2700
        while True:
            try:
                if action == "update":
                    runtime_promote(ctx["commit"][:12], None)
                else:
                    p = ctx["prev"]
                    runtime_promote(ctx["commit12"], f"rollback to a runtime that passed its promotion tests "
                                                     f"({p.get('tests', 'recorded')}) on {p.get('time')}")
                return None
            except SystemExit as e:
                if "host heavy lane is held" in str(e) and time.time() < deadline:
                    time.sleep(30)
                    continue
                raise nu.StepFailed(f"Switching versions was refused: {str(e)[:200]}. Nothing was changed.")

    def build_app(ctx):
        import appinstall
        ctx["exe"] = _build_app(ctx["source"], ctx)
        ctx["exe_sha256"] = appinstall._sha256(ctx["exe"])  # SIGN 4: checked again right before install
        return "App built"

    def install_app(ctx):
        import appinstall
        if action == "update":
            if "exe" not in ctx:
                raise nu.Skipped("No new app was built; the current app stays.")
            if appinstall._sha256(ctx["exe"]) != ctx.get("exe_sha256"):
                raise nu.StepFailed("The built program changed after it was built; it was not installed.")
            # D157: every DLL the program imports that the build put beside it (WebView2Loader.dll with the GNU
            # toolchain: the first install shipped NEXUS.exe alone and could not start)
            exe = ctx["exe"]
            companions = [exe.parent / n for n in appinstall.pe_imports(exe) if (exe.parent / n).is_file()]
            appinstall.install(exe, root, ctx["commit"][:12], ctx["label"], companions)
        else:
            try:
                appinstall.select(root, ctx["commit12"])
            except ValueError:
                raise nu.Skipped("The app stays as it is: no app was installed for that version.")
        sc = appinstall.ensure_shortcuts(root)
        appinstall.prune(root)
        bad = [k for k, v in sc.items() if not v.get("ok")]
        return "Start-menu shortcut updated" if not bad else f"Shortcut not updated: {', '.join(bad)}"

    def verify_app(ctx):
        """D157 (owner rule APPSMOKE): an update is done only when the INSTALLED app, launched as the shortcut does,
        opens, loads and reaches the API, and closes cleanly. If not, the update rolls back by itself."""
        import appinstall
        ok, detail = appinstall.smoke(root)
        if ok:
            return detail
        if action != "update":
            raise nu.StepFailed(f"The app does not start correctly after the rollback: {detail}.")
        undone = []
        prev_app = (appinstall.current(root) or {}).get("previous")
        try:
            if prev_app:
                appinstall.select(root, prev_app)
                appinstall.ensure_shortcuts(root)
                undone.append("the app")
        except ValueError:
            pass  # the previous app is incomplete; the runtime is still rolled back
        if ctx.get("from_runtime"):
            try:
                runtime_promote(ctx["from_runtime"], "automatic rollback: the installed app failed its start check")
                undone.append("NEXUS services")
                _restart_services(ctx)
            except (SystemExit, nu.StepFailed) as e:
                raise nu.StepFailed(f"The installed app did not start correctly ({detail}), and the automatic "
                                    f"rollback failed: {str(e)[:200]}. Use Roll back.")
        raise nu.StepFailed(f"The installed app did not start correctly ({detail}). "
                            + (f"Rolled back automatically: {' and '.join(undone)} are back on the previous version."
                               if undone else "Nothing could be rolled back automatically; use Roll back."))

    return nu.Steps(check=check, gate=gate, snapshot=snapshot, promote=promote, build_app=build_app,
                    install_app=install_app, restart=_restart_services, verify_app=verify_app)


def install_launcher() -> Path:
    """<data root>/bin/dcc.py: the command prompts and principals use, so they always run promoted code."""
    p = data_root() / "bin" / "dcc.py"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(LAUNCHER, encoding="utf-8")
    write_json(p.parent / "launcher.json", {"python": service_python()})  # read by the desktop app (dcc_control)
    return p


def resolve_runtime(choice: str | None, proj: dict) -> tuple[str, Path]:
    choice = choice or proj.get("runtime") or "current"
    if choice == "dev":
        return "dev", SOURCE_ROOT
    rid = runtime_current() if choice == "current" else choice
    if not rid:
        raise SystemExit("no promoted runtime: run `dcc runtime snapshot` and `dcc runtime promote`, "
                         "or pass --runtime dev explicitly")
    rid = resolve_runtime_id(rid)
    return rid, runtime_verify(rid)


# ------------------------------------------------------------------------------------------ service runtime (D99)
def service_python() -> str:
    """D99 (MXCOMNI §2): the interpreter NEXUS services run on. The owner selects the verified dedicated NEXUS Python
    with `dcc service use-dedicated` (<data root>/service.json); without that selection, the interpreter running
    this command. A selected interpreter that has disappeared is refused, never silently replaced."""
    f = data_root() / "service.json"
    if not f.is_file():
        return sys.executable
    py = read_json(f).get("python")
    if not py or not Path(py).is_file():
        raise SystemExit(f"service python {py!r} from {f} is missing; run `dcc service use-dedicated` or "
                         "`dcc service use-current`")
    return py


def service_use(dedicated: bool, version: str | None) -> dict:
    refuse_inside_worker("select the service interpreter")
    f = data_root() / "service.json"
    if not dedicated:
        f.unlink(missing_ok=True)
        return {"python": sys.executable, "selected": "current"}
    sys.path.insert(0, str(HERE))
    import agentpython
    root = agentpython.tools_root()
    vers = sorted((d for d in root.iterdir() if d.is_dir() and (d / "python.exe").is_file()
                   and (d / agentpython.MANIFEST).is_file()),
                  key=lambda d: tuple(int(x) for x in re.findall(r"\d+", d.name)))
    if version:
        vers = [d for d in vers if d.name == version]
    if not vers:
        raise SystemExit(f"no verified dedicated Python under {root}")
    d = vers[-1]
    v = agentpython.verify(d, full=True)
    if not v.get("ok"):
        raise SystemExit(f"dedicated Python {d} failed verification: {v.get('problems')}")
    py = d / "python.exe"
    r = subprocess.run([str(py), "-I", "-c", "import sqlite3, ctypes, ssl, json; print('ok')"], capture_output=True,
                       text=True, timeout=60, creationflags=0x08000000 if sys.platform == "win32" else 0)
    if r.returncode != 0 or "ok" not in r.stdout:
        raise SystemExit(f"dedicated Python {py} cannot run NEXUS services: {r.stderr.strip()[:300]}")
    write_json(f, {"python": str(py), "version": d.name, "selected_utc": now()})
    return {"python": str(py), "selected": "dedicated", "version": d.name}


HIDDEN_DETACHED = 0x00000200 | 0x08000000  # NEW_PROCESS_GROUP | NO_WINDOW (D93)


def _spawn_service(args: list[str], log: Path) -> subprocess.Popen:
    log.parent.mkdir(parents=True, exist_ok=True)
    out = open(log, "a", encoding="utf-8")
    try:
        try:
            return subprocess.Popen(args, env=_clean_env(), stdin=subprocess.DEVNULL, stdout=out,
                                    stderr=subprocess.STDOUT, creationflags=HIDDEN_DETACHED | 0x01000000,
                                    close_fds=True)
        except OSError:  # breakaway refused by an enclosing job
            return subprocess.Popen(args, env=_clean_env(), stdin=subprocess.DEVNULL, stdout=out,
                                    stderr=subprocess.STDOUT, creationflags=HIDDEN_DETACHED, close_fds=True)
    finally:
        out.close()


def api_alive() -> bool:
    try:
        p, st = (data_root() / "api" / "api.pid").read_text().split()
        return _alive(int(p), st)
    except (OSError, ValueError):
        return False


def api_start(wait: float = 30) -> dict:
    """Start the local API in the background on the service interpreter and keep it: the keeper restarts it after
    an unexpected end until `dcc api stop`."""
    refuse_inside_worker("start the API")
    api_dir = data_root() / "api"
    api_dir.mkdir(parents=True, exist_ok=True)
    (api_dir / "keep").write_text(now(), encoding="utf-8")
    if api_alive():
        return {"running": True, "started": False}
    (api_dir / "STOP").unlink(missing_ok=True)
    p = _spawn_service([service_python(), str(install_launcher()), "api", "serve"], api_dir / "api-console.log")
    end = time.time() + wait
    while time.time() < end:
        if api_alive():
            return {"running": True, "started": True, "launcher_pid": p.pid}
        if p.poll() not in (None, 0):
            raise SystemExit(f"API exited during start (code {p.returncode}); see {api_dir / 'api-console.log'}")
        time.sleep(0.3)
    raise SystemExit(f"API not ready within {wait:g} s")


def keeper_dir() -> Path:
    return data_root() / "keeper"


def keeper_alive() -> bool:
    try:
        p, st = (keeper_dir() / "keeper.pid").read_text().split()
        return _alive(int(p), st)
    except (OSError, ValueError):
        return False


def autonomy(op: str, reason: str = "", by: str = "owner") -> dict:
    """D139 (H1DIR §4): "Pause all autonomy" for every project and principal. The switch is one file in the data root
    (read by every supervisor each tick); every change is appended to autonomy-audit.jsonl."""
    f = data_root() / "autonomy-paused.json"
    audit = data_root() / "autonomy-audit.jsonl"
    if op in ("pause", "resume"):
        rec = {"utc": now(), "op": op, "reason": reason[:300], "by": by}
        if op == "pause":
            write_json(f, {"paused": True, "since": rec["utc"], "reason": reason[:300], "by": by})
        else:
            f.unlink(missing_ok=True)
        with open(audit, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
    state = read_json(f) if f.is_file() else None
    return {"paused": bool(state), "since": (state or {}).get("since"), "reason": (state or {}).get("reason"),
            "note": "running work finishes; nothing new is dispatched and no principal is woken" if state else
            "autonomy running"}


GATE_STEPS = ("pytest", "tsc", "vitest", "cargo")


def cpu_busy_percent(seconds: float = 2.0) -> float | None:
    """Host CPU use over a short window (GetSystemTimes), or None where unavailable."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    def sample():
        i, k, u = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u))
        v = lambda f: (f.dwHighDateTime << 32) | f.dwLowDateTime
        return v(i), v(k), v(u)
    i0, k0, u0 = sample()
    time.sleep(seconds)
    i1, k1, u1 = sample()
    total = (k1 - k0) + (u1 - u0)  # kernel time includes idle
    return round(100.0 * (total - (i1 - i0)) / total, 1) if total else None


def gate_settings() -> dict:
    """D144/D149: `<data root>/config.json` `gate_max_wait_min` (default 30) and `gate_max_cpu` (opt-in CPU wait; default none)."""
    f = data_root() / "config.json"
    cfg = read_json(f) if f.is_file() else {}
    mc = cfg.get("gate_max_cpu")  # D149: waiting for a quiet CPU is opt-in; by default the gate adapts to load
    return {"max_wait_min": float(cfg.get("gate_max_wait_min", 30)), "max_cpu": float(mc) if mc is not None else None}


def gate_override(reason: str) -> dict:
    """D144 (BUNDLE): the owner's audited "run anyway" for gates waiting on a busy CPU. It never lets two NEXUS heavy
    jobs overlap (the host lane still applies); it only waives the CPU check, which sees jobs outside NEXUS."""
    gd = data_root() / "gates"
    gd.mkdir(parents=True, exist_ok=True)
    rec = {"utc": now(), "op": "run_anyway", "reason": reason[:300], "by": "owner",
           "waiting": [w.get("who") for w in gates_waiting()]}
    write_json(gd / "run-anyway.json", rec)
    with open(gd / "override-audit.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + chr(10))
    return rec


def gates_waiting() -> list[dict]:
    """Every gate waiting for the host heavy lane or a quiet CPU, for the app (read-only)."""
    out = []
    for f in sorted((data_root() / "gates" / "waiting").glob("*.json")):
        try:
            w = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if w.get("pid") and not _alive(int(w["pid"]), w.get("pid_start")):
            f.unlink(missing_ok=True)  # its gate process is gone
            continue
        out.append(w)
    return out


SUMMARY_RE = re.compile(r"\b(passed|failed|test result|error)\b", re.I)


def step_summary(tail: bytes) -> str:
    """The last line of a step's output that reports counts (pytest, vitest, cargo), else its last line."""
    lines = [l.strip() for l in tail.decode("utf-8", "replace").strip().splitlines() if l.strip()]
    counts = [l for l in lines if SUMMARY_RE.search(l)]
    return (counts or lines or [""])[-1][:300]


def gate_mutate(repo: Path, only: list[str] | None, max_wait_min: float) -> int:
    """D146 (MUTATE): run the mutation catalogue under the host heavy lane (waiting like a gate, D144)."""
    import hostlane
    import mutation
    root = data_root()
    who, t0 = f"gate mutate {repo.name}", time.time()
    while True:
        taken, why = hostlane.acquire(root, who, "mutation catalogue")
        if taken:
            break
        if (time.time() - t0) / 60 >= max_wait_min:
            print(json.dumps({"verdict": "gave_up", "reason": why}, indent=2))
            return 3
        time.sleep(30)
    try:
        head = git("rev-parse", "HEAD", cwd=repo)
        out_dir = root / "gates" / f"{now().replace(':', '').replace('-', '')}-mutate-{head[:12]}"
        out_dir.mkdir(parents=True, exist_ok=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ADCC_", "DCC_")) and k != "KILO_CONFIG"}
        site = Path(sys.executable).parent.parent / f"{Path(sys.executable).parent.name}-test"
        if site.is_dir():
            env.update(PYTHONPATH=str(site), PYTHONNOUSERSITE="1")
        env["NEXUS_IN_HOST_LANE"] = "1"
        rec = mutation.run(repo, out_dir, env, only)
    finally:
        hostlane.release(root, who)
    write_json(out_dir / "mutate.json", rec)
    print(json.dumps({**rec, "output": str(out_dir)}, indent=2))
    return 0 if rec["verdict"] == "passed" else 1


LOAD_PROFILES = (  # D149 (LOADGATE): (upper CPU %, profile). Fewer vitest workers and longer budgets under load.
    (60.0, {"tier": "normal", "vitest_workers": 6, "test_timeout_ms": 15000, "hook_timeout_ms": 30000}),
    (85.0, {"tier": "busy", "vitest_workers": 3, "test_timeout_ms": 30000, "hook_timeout_ms": 60000}),
    (101.0, {"tier": "heavy", "vitest_workers": 2, "test_timeout_ms": 45000, "hook_timeout_ms": 90000}),
)
RERUN_MAX = 25  # more failures than this are not "a few flaky tests": no rerun, a real failure


def load_profile(load: float | None) -> dict:
    """The gate settings for a host CPU load (unknown load: the busy profile, the safe middle)."""
    if load is None:
        return dict(LOAD_PROFILES[1][1])
    for upper, prof in LOAD_PROFILES:
        if load < upper:
            return dict(prof)
    return dict(LOAD_PROFILES[-1][1])


def pytest_failures(text: str) -> list[str]:
    """Node ids from pytest's short summary (`FAILED a.py::t - ...`, `ERROR a.py::t`); [] if none are named."""
    out = []
    for line in text.splitlines():
        m = re.match(r"^(FAILED|ERROR) (\S+?\.py(?:::\S+)?)(?: - |$)", line.strip())
        if m and m.group(2) not in out:
            out.append(m.group(2))
    return out


def vitest_failures(report: dict | None, all_files: list[str]) -> list[str] | None:
    """Test files that failed or never reported (a worker that could not start), from vitest's JSON report;
    None when there is no usable report (then no rerun: a real failure)."""
    if not isinstance(report, dict) or not isinstance(report.get("testResults"), list):
        return None
    norm = lambda p: str(p).replace("\\", "/").lower()
    seen, failed = set(), []
    for f in report["testResults"]:
        name = norm(f.get("name", ""))
        seen.add(name)
        if f.get("status") == "failed" or any(a.get("status") == "failed" for a in f.get("assertionResults", [])):
            failed.append(f["name"])
    failed += [f for f in all_files if norm(f) not in seen]
    return failed


class _LoadSampler:
    """Samples host CPU every `every` seconds in a thread while a step runs (average and peak)."""

    def __init__(self, every: float = 20.0):
        import threading
        self.every, self.samples, self.stop = every, [], threading.Event()
        self.t = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self.stop.wait(self.every):
            v = cpu_busy_percent(1.0)
            if v is not None:
                self.samples.append(v)

    def __enter__(self):
        self.t.start()
        return self

    def __exit__(self, *a):
        self.stop.set()
        self.t.join(timeout=5)

    def summary(self) -> dict:
        s = self.samples
        return {"samples": len(s), "avg": round(sum(s) / len(s), 1) if s else None, "max": max(s) if s else None}


def gate_run(repo: Path, only: list[str] | None, max_cpu: float | None, max_wait_min: float, poll_s: float = 30.0,
             run_anyway: str | None = None) -> tuple[int, dict]:
    """D144/D149: the full gate, serially, under the host heavy lane, on a busy machine.

    * It waits only for other NEXUS heavy jobs (the host lane); never for the owner's own work. Waiting for a quiet
      CPU is opt-in (`max_cpu`, `gate_max_cpu`), with the owner's audited "run anyway" (D144).
    * It adapts instead (LOADGATE): the CPU load at the start picks the profile (vitest workers and test/hook
      timeouts); the load, the profile and the settings used are recorded, with load samples during each step.
    * A pytest or vitest failure is rerun once in isolation (only the failing tests or files; vitest on one
      worker). Passing then, it is reported as load-related (with the load when it failed) and does not fail the
      gate; failing again, or not identifiable, it is a real failure.
    The result is bound to the head and a clean checkout (untracked files included, D146)."""
    import hostlane
    sys.path.insert(0, str(HERE))
    import orch
    root = data_root()
    head = git("rev-parse", "HEAD", cwd=repo)
    tree = lambda: "clean" if not git("status", "--porcelain", cwd=repo).strip() else "dirty"
    rec = {"repo": str(repo), "head": head, "tree_before": tree(), "started": now(), "steps": [],
           "load_related": []}
    who = f"gate run {repo.name}"
    wfile = root / "gates" / "waiting" / f"gate-run-{os.getpid()}.json"
    override_file = root / "gates" / "run-anyway.json"
    if run_anyway:
        rec["override"] = gate_override(run_anyway)
    t_wait, load = time.time(), None
    try:
        while True:
            why, kind = hostlane.busy_reason(root), "lane"
            if why is None and max_cpu is not None:  # opt-in: wait for a quiet CPU (D144)
                waived = bool(run_anyway) or override_file.exists()
                load = None if waived else cpu_busy_percent()
                if waived and "override" not in rec:
                    rec["override"] = read_json(override_file)
                if load is not None and load > max_cpu:
                    why, kind = f"the host CPU is {load}% busy (limit {max_cpu:g}%); a heavy job outside NEXUS", "cpu"
            if why is None:
                taken, why = hostlane.acquire(root, who, f"full gate of {head[:12]}")
                if taken:
                    break
            waited = (time.time() - t_wait) / 60
            if waited >= max_wait_min:
                return 3, {**rec, "verdict": "gave_up", "cpu_percent": load, "waited_min": round(waited, 2),
                           "reason": f"waited {waited:.1f} min (limit {max_wait_min:g}) for the "
                                     f"{'CPU' if kind == 'cpu' else 'host heavy lane'}: {why}"}
            write_json(wfile, {"who": who, "kind": kind, "reason": why, "head": head, "repo": str(repo),
                               "since": rec["started"], "waited_min": round(waited, 1), "max_wait_min": max_wait_min,
                               "pid": os.getpid(), "pid_start": orch.proc_start(os.getpid()),
                               "can_run_anyway": kind == "cpu"})
            time.sleep(poll_s)
    finally:
        wfile.unlink(missing_ok=True)
    if override_file.exists():
        override_file.unlink(missing_ok=True)  # one override admits the gates waiting now, not later ones
    load = cpu_busy_percent() if load is None else load
    prof = load_profile(load)
    rec["load"] = {"cpu_percent_at_start": load, "profile": prof}
    import nexusupdate
    rec["suite_mode"] = nexusupdate.SUITE_MODE  # D203: pytest runs below exactly as the promotion runs it
    out_dir = root / "gates" / f"{now().replace(':', '').replace('-', '')}-{head[:12]}"
    out_dir.mkdir(parents=True, exist_ok=True)
    desktop = repo / "apps" / "desktop"
    npx = shutil.which("npx") or "npx"
    py_env = {k: v for k, v in os.environ.items() if not k.startswith(("ADCC_", "DCC_")) and k != "KILO_CONFIG"}
    site = Path(sys.executable).parent.parent / f"{Path(sys.executable).parent.name}-test"
    if site.is_dir():
        py_env.update(PYTHONPATH=str(site), PYTHONNOUSERSITE="1")
    py_env["NEXUS_IN_HOST_LANE"] = "1"  # D146: this run holds the lane (conftest lets only lane holders run)
    cargo_env = dict(os.environ)
    extra = [str(p) for p in (Path.home() / ".cargo" / "bin", Path("C:/msys64/mingw64/bin")) if p.is_dir()]
    cargo_env["PATH"] = os.pathsep.join(extra + [cargo_env.get("PATH", "")])  # windres for build.rs re-runs
    vitest_json = out_dir / "vitest.json"
    vitest_settings = [f"--maxWorkers={prof['vitest_workers']}", f"--testTimeout={prof['test_timeout_ms']}",
                       f"--hookTimeout={prof['hook_timeout_ms']}"]
    plan = {"pytest": (suite_argv("-q", "-rfE", "-p", "no:cacheprovider"), repo, py_env, 5400),  # D203: as promote
            "tsc": ([npx, "tsc", "--noEmit"], desktop, None, 900),
            # D138: --configLoader runner: the default loader writes node_modules/.vite-temp, which is read-only
            # in a Low worker's linked node_modules (H1.2 qualification Q-VT); the same loader everywhere.
            "vitest": ([npx, "vitest", "run", "--configLoader", "runner", *vitest_settings, "--reporter=default",
                        "--reporter=json",
                        f"--outputFile={vitest_json}"], desktop, None, 2700),
            "cargo": (["cargo", "test"], desktop / "src-tauri", cargo_env, 2700)}

    def run(argv, cwd, env, limit, out_name):
        exe = shutil.which(argv[0], path=(env or os.environ).get("PATH"))  # resolve with the step's PATH (D144)
        argv = [exe or argv[0], *argv[1:]]
        flags = SUITE_FLAGS if out_name.startswith("pytest") else 0  # D203: the promotion's mode
        with open(out_dir / out_name, "wb") as out:
            try:
                return subprocess.run(argv, cwd=str(cwd), env=env, stdout=out, stderr=subprocess.STDOUT,
                                      stdin=subprocess.DEVNULL, timeout=limit, creationflags=flags).returncode
            except subprocess.TimeoutExpired:
                return None
            except OSError as exc:
                rec["error"] = f"{out_name}: {exc}"[:300]
                return None

    try:
        for name in GATE_STEPS:
            if only and name not in only:
                continue
            argv, cwd, env, limit = plan[name]
            if not cwd.is_dir():
                rec["steps"].append({"step": name, "skipped": f"{cwd} not present"})
                continue
            t0 = time.time()
            with _LoadSampler() as sampler:
                code = run(argv, cwd, env, limit, f"{name}.out")
            step = {"step": name, "exit_code": code, "duration_s": round(time.time() - t0, 1),
                    "summary": step_summary((out_dir / f"{name}.out").read_bytes()[-6000:]),
                    "settings": vitest_settings if name == "vitest" else [], "load": sampler.summary()}
            if code not in (0, None) and name in ("pytest", "vitest"):
                text = (out_dir / f"{name}.out").read_text(encoding="utf-8", errors="replace")
                if name == "pytest":
                    failing = pytest_failures(text)
                    rerun = suite_argv("-q", "-rfE", "-p", "no:cacheprovider", *failing)
                else:
                    try:
                        report = json.loads(vitest_json.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        report = None
                    files = sorted(str(p) for p in (desktop / "src").rglob("*.test.ts*"))
                    failing = vitest_failures(report, files) or []
                    rerun = [npx, "vitest", "run", "--configLoader", "runner", "--maxWorkers=1",
                             f"--testTimeout={prof['test_timeout_ms']}",
                             f"--hookTimeout={prof['hook_timeout_ms']}", *failing]
                if failing and len(failing) <= RERUN_MAX:
                    rr = run(rerun, cwd, env, limit, f"{name}.rerun.out")
                    step["isolated_rerun"] = {"tests": failing, "exit_code": rr,
                                              "summary": step_summary((out_dir / f"{name}.rerun.out")
                                                                      .read_bytes()[-6000:])}
                    if rr == 0:
                        step["exit_code_first_run"], step["exit_code"] = code, 0
                        step["verdict"] = "passed after an isolated rerun (load-related)"
                        rec["load_related"] += [{"step": name, "test": t, "cpu_at_start": load,
                                                 "step_load": step["load"]} for t in failing]
                    else:
                        step["verdict"] = "real failure (failed again in isolation)"
                else:
                    step["verdict"] = ("real failure (no identifiable failing tests)" if not failing else
                                       f"real failure ({len(failing)} failing, more than {RERUN_MAX}: not rerun)")
            rec["steps"].append(step)
            if step["exit_code"] != 0:
                break
    finally:
        hostlane.release(root, f"gate run {repo.name}")
    rec.update(head_after=git("rev-parse", "HEAD", cwd=repo), tree_after=tree(), ended=now(), output=str(out_dir))
    ran = [s for s in rec["steps"] if "exit_code" in s]
    if rec["head_after"] != head or rec["tree_before"] != "clean" or rec["tree_after"] != "clean":
        rec["verdict"] = "invalidated"
    else:
        rec["verdict"] = "passed" if ran and all(s["exit_code"] == 0 for s in ran) else "failed"
    write_json(out_dir / "gate.json", rec)
    return (0 if rec["verdict"] == "passed" else 1), rec


AUTOSTART_NAME = "NEXUS keeper.lnk"


def startup_folder() -> Path:
    """The current user's Startup folder as Windows reports it (CSIDL_STARTUP), never a hard-coded path."""
    if sys.platform != "win32":
        raise SystemExit("sign-in start is implemented for Windows")
    import ctypes
    buf = ctypes.create_unicode_buffer(1024)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 7, None, 0, buf) != 0:
        raise SystemExit("could not resolve the Startup folder")
    return Path(buf.value)


def autostart_target() -> tuple[str, str]:
    """(program, arguments) for the sign-in start of THIS installation: the windowless twin of the service
    interpreter running the installed launcher's `keeper run` (the keeper then restarts supervisors and the API)."""
    py = Path(service_python())
    w = py.with_name("pythonw.exe")
    return str(w if w.is_file() else py), f'"{install_launcher()}" keeper run'


def autostart(state: str) -> dict:
    """D123 (APPCTL): `on` enables the keeper and writes a per-user Startup shortcut; `off` removes it (the running
    keeper is left alone); `status` reports. No administrator rights, registry, scheduled task or service."""
    lnk = startup_folder() / AUTOSTART_NAME
    prog, args = autostart_target()
    if state == "on":
        kd = keeper_dir()
        kd.mkdir(parents=True, exist_ok=True)
        (kd / "enabled").write_text(now(), encoding="utf-8")
        (kd / "STOP").unlink(missing_ok=True)
        ps = ("$ws=New-Object -ComObject WScript.Shell;$s=$ws.CreateShortcut($env:NX_LNK);$s.TargetPath=$env:NX_PROG;"
              "$s.Arguments=$env:NX_ARGS;$s.WorkingDirectory=$env:NX_CWD;$s.WindowStyle=7;"
              "$s.Description='NEXUS: start the keeper at sign-in (D123)';$s.Save()")
        env = dict(os.environ, NX_LNK=str(lnk), NX_PROG=prog, NX_ARGS=args, NX_CWD=str(data_root()))
        pwsh = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        r = subprocess.run([str(pwsh), "-NoProfile", "-NonInteractive", "-Command", ps], env=env,
                           capture_output=True, text=True, timeout=60, creationflags=0x08000000)
        if r.returncode != 0 or not lnk.is_file():
            raise SystemExit(f"could not create the sign-in shortcut: {r.stderr.strip()[-300:]}")
        keeper_ensure()
    elif state == "off":
        for i in range(40):  # a fresh shortcut is briefly held by Explorer or the virus scanner (sharing violation)
            try:
                lnk.unlink(missing_ok=True)
                break
            except PermissionError:
                if i == 39:
                    raise
                time.sleep(0.25)
    return {"autostart": lnk.is_file(), "shortcut": str(lnk), "program": prog, "arguments": args,
            "keeper_enabled": (keeper_dir() / "enabled").exists(), "keeper_running": keeper_alive()}


def keeper_ensure() -> bool:
    """Start the keeper when the owner enabled it and it is not running (supervisors and `supervisor start`)."""
    if not (keeper_dir() / "enabled").exists() or keeper_alive():
        return False
    _spawn_service([service_python(), str(install_launcher()), "keeper", "run"], keeper_dir() / "keeper-console.log")
    return True


class _KeeperEnv:
    def projects(self):
        return all_projects(include_archived=True)

    def supervisor_info(self, pid_):
        return supervisor_info(pid_)

    def started_before(self, pid_):
        return (project_dir(pid_) / "state" / "supervisor-launch.json").is_file()

    def start_supervisor(self, pid_):
        r = subprocess.run([service_python(), str(install_launcher()), "supervisor", "start", pid_],
                           env=_clean_env(), capture_output=True, text=True, timeout=180,
                           creationflags=0x08000000 if sys.platform == "win32" else 0)
        if r.returncode != 0:
            raise RuntimeError((r.stdout + r.stderr).strip()[-300:])

    def api_keep(self):
        return (data_root() / "api" / "keep").exists()

    def api_alive(self):
        return api_alive()

    def start_api(self):
        api_start()


def keeper_notify(kd: Path, root: Path, runner, app_open: bool) -> list[str]:
    """D176 (no silent stalls): while the app is closed, owner alerts that need action reach the desktop as a Windows
    notification, once per alert occurrence (desknotify). With the app open its banners show them instead."""
    sys.path.insert(0, str(HERE))
    import alerts
    import desknotify
    if app_open:
        return []
    return desknotify.notify_new(kd / "desknotify.json", alerts.active(root), runner, time.time())


def keeper_spawn_guard(root: Path, hosts: int | None = None) -> dict | None:
    """D201: above the console-host limit, pause all autonomy (once) and raise the "stopped" alert `spawn-runaway`
    (banner, and a desktop notification while the app is closed). The alert clears below half the limit; autonomy
    stays paused until the owner resumes it. Returns what tripped, or None."""
    sys.path.insert(0, str(HERE))
    import alerts
    import nowindow
    hosts = nowindow.console_hosts() if hosts is None else hosts
    limit = nowindow.host_limit()
    if nowindow.runaway(hosts, limit):
        paused = (root / "autonomy-paused.json").exists()
        if not paused:
            autonomy("pause", f"runaway guard: {hosts} console hosts open (limit {limit})", by="keeper (D201)")
        nowindow.raise_runaway_alert(root, hosts, limit)
        return {"hosts": hosts, "limit": limit, "paused_now": not paused}
    if hosts < limit // 2:
        alerts.clear(root, nowindow.ALERT_ID)
    return None


def _toast_runner(argv: list[str], env: dict) -> int:
    sys.path.insert(0, str(HERE))
    import nowindow
    with nowindow.exempt():  # D201: the runaway banner's own desktop notification must still go out
        return subprocess.run(argv, env={**os.environ, **env}, capture_output=True, timeout=30,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode


def keeper_run(once: bool = False) -> int:
    """The keeper loop: one instance per data root; ends on <data root>/keeper/STOP or when disabled."""
    sys.path.insert(0, str(HERE))
    import orch
    import keeper as kp
    kd = keeper_dir()
    kd.mkdir(parents=True, exist_ok=True)
    pidf = kd / "keeper.pid"
    if keeper_alive():
        raise SystemExit("keeper already running")
    pidf.unlink(missing_ok=True)
    pidf.write_text(f"{os.getpid()} {orch.proc_start(os.getpid())}")
    k = kp.Keeper(data_root(), _KeeperEnv())
    k.log(service="keeper", action="started", pid=os.getpid(), python=sys.executable)
    import tailnet
    import gateway
    last_route_check = 0.0
    last_notify = 0.0
    try:
        while True:
            if (kd / "STOP").exists() or not (kd / "enabled").exists():
                k.log(service="keeper", action="stopped")
                return 0
            if time.time() - last_notify >= 60:  # D176: owner alerts reach the desktop while the app is closed
                last_notify = time.time()
                try:  # D201: a runaway spawner anywhere on this machine pauses all autonomy and raises the banner
                    tripped = keeper_spawn_guard(data_root())
                    if tripped:
                        k.log(service="spawn_guard", action="tripped", **tripped)
                except Exception as exc:  # noqa: BLE001 - the guard check never stops the keeper; it is logged
                    k.log(service="spawn_guard", action="check_failed", error=type(exc).__name__)
                try:
                    import appinstall
                    app_open = bool(appinstall.exit_watch(data_root(), lambda pid: _alive(pid, None))["running"])
                    sent = keeper_notify(kd, data_root(), _toast_runner, app_open)
                    if sent:
                        k.log(service="notify", action="sent", ids=sent)
                except Exception as exc:  # noqa: BLE001 - a notification never stops the keeper; it is logged
                    k.log(service="notify", action="failed", error=type(exc).__name__)
            if time.time() - last_route_check >= 300:  # D133: at start and every 5 minutes
                last_route_check = time.time()
                try:  # D154: no-read-up on protected roots and Android device tools; re-applied, else an alert
                    import hostlabels
                    lab = hostlabels.keeper_pass(data_root())
                    if any(c.get("applied") or c.get("failed") for c in lab.values()):
                        k.log(service="hostlabels", action="pass", counts=lab)
                except Exception as exc:  # noqa: BLE001 - a label pass never stops the keeper; it is logged
                    k.log(service="hostlabels", action="pass_failed", error=type(exc).__name__)
                try:  # D162 (app audit #3): an app that ended without its clean-exit mark raises an owner alert
                    import alerts
                    import appinstall
                    w = appinstall.exit_watch(data_root(), lambda pid: _alive(pid, None))
                    if w["unexpected"]:
                        last = w["unexpected"][-1]
                        when = datetime.fromtimestamp(last.get("unix_time") or time.time()).strftime("%a %H:%M")
                        alerts.raise_alert(data_root(), "app-exit", f"The NEXUS app (started {when}) ended "
                                           "unexpectedly, without closing normally. Reopen it from the shortcut; if "
                                           "this repeats, tell the principal.", severity="warning")
                        k.log(service="app", action="unexpected_exit", count=len(w["unexpected"]))
                    elif w["running"]:
                        alerts.clear(data_root(), "app-exit")
                except Exception as exc:  # noqa: BLE001 - the watch never stops the keeper; it is logged
                    k.log(service="app", action="watch_failed", error=type(exc).__name__)
                try:  # D200: one host-wide low-disk alert (thresholds in <data root>/keeper/config.json)
                    import retention
                    try:
                        kcfg = read_json(kd / "config.json")
                    except (OSError, ValueError):
                        kcfg = {}
                    level = retention.check_disk(data_root(), {k_: kcfg[k_] for k_ in
                                                               ("disk_warn_free_gb", "disk_action_free_gb")
                                                               if k_ in kcfg})
                    if level in ("warning", "action"):
                        k.log(service="disk", action=level)
                except Exception as exc:  # noqa: BLE001 - the disk check never stops the keeper; it is logged
                    k.log(service="disk", action="check_failed", error=type(exc).__name__)
                try:  # D207: a project's worker program missing or changed raises a plain owner alert
                    import workerbin
                    wb = workerbin.keeper_pass(data_root(), all_projects(), kd)
                    bad = {p: s for p, s in wb.items() if s != "ok"}
                    if bad:
                        k.log(service="worker_binary", action="alert", projects=bad)
                except Exception as exc:  # noqa: BLE001 - the check never stops the keeper; it is logged
                    k.log(service="worker_binary", action="check_failed", error=type(exc).__name__)
                try:
                    res = tailnet.check(tailnet.expected_port(data_root()))
                    act = tailnet.enforce(data_root(), res, gateway.RemoteState(data_root()))
                    if act["action"] != "none":
                        k.log(service="tailnet", action=act["action"], problems=res["problems"][:10])
                except Exception as exc:  # noqa: BLE001 - a route check never stops the keeper; it is logged
                    k.log(service="tailnet", action="check_failed", error=type(exc).__name__)
            status = k.tick()
            write_json(kd / "status.json", {"utc": now(), "pid": os.getpid(), "services": status})
            if once:
                return 0
            try:
                interval = float(read_json(kd / "config.json").get("interval", kp.INTERVAL))
            except (OSError, ValueError, AttributeError):
                interval = kp.INTERVAL
            end = time.time() + interval
            while time.time() < end and not (kd / "STOP").exists():  # an owner disable takes effect promptly
                time.sleep(0.5)
    finally:
        try:
            if pidf.read_text().split()[0] == str(os.getpid()):
                pidf.unlink()
        except (OSError, IndexError):
            pass


# ------------------------------------------------------------------------------------------ supervisor
def _clean_env() -> dict:
    sys.path.insert(0, str(HERE))
    import orch  # the scrub list lives in one place
    return orch.child_env()


def _alive(pid: int, start) -> bool:
    sys.path.insert(0, str(HERE))
    import orch
    return orch.alive(pid, None if start in (None, "None") else int(start))


def supervisor_info(pid_: str) -> dict:
    state = project_dir(pid_) / "state"
    info = {"running": False}
    pf = state / "supervisor.pid"
    if pf.is_file():
        try:
            spid, start = pf.read_text().split()
            info.update(pid=int(spid), running=_alive(int(spid), start))
        except ValueError:
            info["pid_file"] = "unreadable"
    for name, key in (("supervisor-launch.json", "launch"), ("supervisor.json", "last_tick")):
        try:  # unreadable while being rewritten -> unknown, never an exception (D24)
            data = read_json(state / name)
            info[key] = data if key == "launch" else data.get("last_tick")
        except (OSError, ValueError):
            pass
    info["stop_requested"] = (state / "STOP").exists()
    info["paused"] = (state / "PAUSE").exists()
    return info


def validated_launch_env(env: dict, cfg_file: Path) -> tuple[dict, dict]:
    """D25: validate the PATH the supervisor (and so every worker/principal) inherits; repair it from the
    registry's user/machine values when broken (e.g. a literal ${PATH} from an IDE setting); refuse to start
    when a configured executable cannot be resolved to a real file."""
    import launchenv
    cfg = read_json(cfg_file)
    exes = {"python": sys.executable, "git": "git"}
    for key in ("worker_command", "architect_command"):
        if cfg.get(key):
            exes[key] = str(cfg[key][0])
    rep = launchenv.check(env, exes)
    summary = {"path_ok": rep["path_ok"], "problems": rep["problems"], "repaired": False,
               "executables": {k: v["resolved"] for k, v in rep["executables"].items()}}
    if not rep["path_ok"] and rep["repaired_path"] and not rep["repaired_problems"]:
        env = dict(env, PATH=rep["repaired_path"])
        summary["repaired"] = True
    missing = [k for k, v in rep["executables"].items() if not v["resolved"]]
    if missing:
        raise SystemExit(f"launch environment invalid: cannot resolve {missing}; PATH problems {rep['problems']}")
    return env, summary


def supervisor_start(pid_: str, runtime: str | None, wait: float) -> dict:
    refuse_inside_worker("start a supervisor")
    proj = load_project(pid_)
    pdir = project_dir(pid_)
    state = pdir / "state"
    cur = supervisor_info(pid_)
    if cur["running"]:
        raise SystemExit(f"supervisor of {pid_} already running (pid {cur['pid']}); refusing duplicate")
    rid, rdir = resolve_runtime(runtime, proj)
    (state / "STOP").unlink(missing_ok=True)  # a STOP left by a completed stop would end the new one at once
    env = _clean_env()
    env, launch_report = validated_launch_env(env, pdir / "command_center.json")
    env["ADCC_CONFIG"] = str(pdir / "command_center.json")
    env["DCC_PROJECT_ID"] = pid_
    env["DCC_RUNTIME"] = rid
    env["DCC_DATA_ROOT"] = str(data_root())  # cross-project slots (D40)
    orch_py = rdir / "src" / "command_center" / "orch.py"
    py = service_python()  # D99: the dedicated NEXUS Python when the owner selected it
    console = open(pdir / "supervisor-console.log", "a", encoding="utf-8")
    console.write(f"\n--- {now()} start runtime {rid} python {py}\n")
    console.flush()
    flags = 0x00000200 | 0x08000000  # NEW_PROCESS_GROUP | NO_WINDOW: a hidden console its children inherit (D93)
    try:
        p = subprocess.Popen([py, str(orch_py), "supervise"], cwd=str(pdir), env=env,
                             stdin=subprocess.DEVNULL, stdout=console, stderr=subprocess.STDOUT,
                             creationflags=flags | 0x01000000, close_fds=True)
    except OSError:
        p = subprocess.Popen([py, str(orch_py), "supervise"], cwd=str(pdir), env=env,
                             stdin=subprocess.DEVNULL, stdout=console, stderr=subprocess.STDOUT,
                             creationflags=flags, close_fds=True)
    console.close()
    end = time.time() + wait
    while time.time() < end:  # readiness: our process owns supervisor.pid and has completed a tick
        info = supervisor_info(pid_)
        if info.get("pid") == p.pid and info["running"] and info.get("last_tick"):
            try:
                sup = read_json(state / "supervisor.json")
            except (OSError, ValueError):
                sup = {}
            if sup.get("pid") == p.pid:
                launch = {"pid": p.pid, "runtime": rid, "runtime_dir": str(rdir), "started": now(),
                          "python": py, "launch_env": launch_report}
                write_json(state / "supervisor-launch.json", launch)
                print(f"supervisor of {pid_} running: pid {p.pid}, runtime {rid}")
                keeper_ensure()
                return launch
        if p.poll() is not None:
            tail = (pdir / "supervisor-console.log").read_text(encoding="utf-8", errors="replace")[-600:]
            raise SystemExit(f"supervisor exited during start (code {p.returncode}):\n{tail}")
        time.sleep(0.2)
    raise SystemExit(f"supervisor pid {p.pid} not ready within {wait:g} s (left running; see supervisor-console.log)")


def supervisor_stop(pid_: str, wait: float) -> bool:
    refuse_inside_worker("stop a supervisor")
    load_project(pid_)
    state = project_dir(pid_) / "state"
    info = supervisor_info(pid_)
    if not info["running"]:
        print(f"supervisor of {pid_} not running")
        return True
    (state / "STOP").write_text(now())
    end = time.time() + wait  # wall-clock deadline (D12)
    while time.time() < end:
        if not supervisor_info(pid_)["running"]:
            print(f"supervisor of {pid_} stopped (pid {info['pid']}); running workers keep running")
            return True
        time.sleep(0.3)
    print(f"supervisor pid {info['pid']} still running after {wait:g} s (STOP is set; not terminated)")
    return False


def store_command(op: str, pid_: str) -> dict:
    """`dcc store check|reprocess` (D39). Reprocessing reads raw provider logs inside DCC (never an agent session)
    and appends re-derived events; history is never rewritten."""
    sys.path.insert(0, str(HERE))
    import contracts
    import ingest
    import normalize
    import store as st
    load_project(pid_)
    state = project_dir(pid_) / "state"
    s = st.Store(state / "dcc.sqlite3", pid_, migrate=False)
    try:
        if op == "check":
            return s.check()
        cfg = read_json(project_dir(pid_) / "command_center.json")
        default_worker = "kilo" if "kilo" in " ".join(cfg.get("worker_command") or []).lower() else "stub"
        try:  # D92: a task's own harness decides its normalizer (agy, codex), else the project's worker command
            harness = {k: v.get("harness") for k, v in read_json(state / "tasks.json").items() if isinstance(v, dict)}
        except (OSError, ValueError, AttributeError):
            harness = {}
        out = {}
        for log in sorted((state / "logs").glob("*.jsonl")):
            tid, _, att = log.stem.rpartition("-")
            worker = harness.get(tid) or default_worker
            if worker in normalize.NORMALIZERS and att.isdigit():
                ctx = contracts.RunContext(pid_, tid, int(att), log.stem, worker, None, "worker", log.name)
                ctx.model = s.observed_model(log.stem)
                out[log.name] = ingest.reprocess_log(s, log, ctx, normalize.NORMALIZERS[worker],
                                                     normalize.NORMALIZER_VERSION[worker])
        for log in sorted((state / "arch-logs").glob("architect-*.jsonl")):
            rid = "arch-" + log.stem.split("-", 1)[1]
            ctx = contracts.RunContext(pid_, None, None, rid, "claude", s.observed_model(rid), "principal", log.name)
            out[log.name] = ingest.reprocess_log(s, log, ctx, normalize.NORMALIZERS["claude"],
                                                 normalize.NORMALIZER_VERSION["claude"])
        changed = {k: v for k, v in out.items() if v["added"]}
        return {"logs": len(out), "logs_changed": len(changed), "changed": changed}
    finally:
        s.close()


def run_orch(pid_: str, args: list[str]) -> int:
    proj = load_project(pid_)
    launch = supervisor_info(pid_).get("launch") or {}
    rdir = Path(launch["runtime_dir"]) if launch.get("runtime_dir") else resolve_runtime(None, proj)[1]
    env = _clean_env()
    env["ADCC_CONFIG"] = str(project_dir(pid_) / "command_center.json")
    env["DCC_DATA_ROOT"] = str(data_root())  # G26: without it `orch sandbox` skipped the host heavy lane (D144)
    return subprocess.run([sys.executable, str(rdir / "src" / "command_center" / "orch.py"), *args], env=env).returncode


# ------------------------------------------------------------------------------------------ CLI
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dcc", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("probe")
    hx = sub.add_parser("host", help="this computer's NEXUS host identity and discovered environment (D59)").add_subparsers(dest="op", required=True)
    hx.add_parser("show")
    hd = hx.add_parser("discover"); hd.add_argument("--json", action="store_true"); hd.add_argument("--no-probe", action="store_true")
    sx = sub.add_parser("security", help="security profile tools (D73-D75)").add_subparsers(dest="area", required=True)
    shl = sx.add_parser("host-labels", help="D154: no-read-up labels on protected roots and Android device tools")
    shl.add_argument("op", choices=["status", "apply", "rollback"])
    shl.add_argument("--group", choices=["protected-roots", "android"], action="append")
    sl = sx.add_parser("labels", help="supervisor-state labelling migration (Mode 1)")
    sl.add_argument("op", choices=["plan", "apply", "verify", "rollback"])
    sl.add_argument("--root", default=None, help="data root (default: this host's)")
    sl.add_argument("--yes", action="store_true", help="required for apply and rollback")
    sg = sx.add_parser("agent-git", help="agent-only Git for Windows copy for Low agents (D79)")
    sg.add_argument("op", choices=["provision", "verify", "prune"])
    sg.add_argument("--full", action="store_true", help="verify: re-hash every file")
    sp = sx.add_parser("agent-python", help="dedicated CPython runtime for Low agents (D83); owner-authorized versions only")
    sp.add_argument("op", choices=["provision", "testenv", "verify"])
    sp.add_argument("version", help="e.g. 3.14.10 (only a version the owner authorized)")
    sp.add_argument("--downloads", default=None, help="download folder (default: %%TEMP%%\\nexus-python-<version>)")
    sp.add_argument("--full", action="store_true")
    pr = sub.add_parser("project").add_subparsers(dest="op", required=True)
    pi = pr.add_parser("init")
    pi.add_argument("--id", required=True); pi.add_argument("--repo", required=True)
    pi.add_argument("--name"); pi.add_argument("--base")
    pi.add_argument("--worker-command"); pi.add_argument("--architect-command")
    pi.add_argument("--worker-model", required=True, help="provider/model as listed by `kilo models`")
    pi.add_argument("--architect-model", required=True, help="e.g. opus or a full model id")
    pi.add_argument("--max-workers", type=int, default=2)
    pi.add_argument("--cargo", action="store_true", help="rotate CARGO_TARGET_DIR for Rust projects")
    pi.add_argument("--security-profile", choices=["restricted-workers", "mode0"], default="restricted-workers",
                    help="D138: workers at Low (default) or trusted development at Medium (explicit choice)")
    pl = pr.add_parser("list"); pl.add_argument("--json", action="store_true"); pl.add_argument("--all", action="store_true")
    pv = pr.add_parser("validate"); pv.add_argument("--repo", required=True); pv.add_argument("--id")
    pa = pr.add_parser("archive"); pa.add_argument("id")
    pu = pr.add_parser("restore"); pu.add_argument("id")
    ps = pr.add_parser("show"); ps.add_argument("id")
    rt = sub.add_parser("runtime").add_subparsers(dest="op", required=True)
    rs = rt.add_parser("snapshot"); rs.add_argument("--source", default=str(SOURCE_ROOT)); rs.add_argument("--ref", default="HEAD")
    rv = rt.add_parser("verify"); rv.add_argument("id")
    rp = rt.add_parser("promote"); rp.add_argument("id"); rp.add_argument("--skip-tests", metavar="REASON")
    rt.add_parser("list")
    for op, hlp in (("update", "CP4: install the approved version (check, gate, snapshot, promote, app, restart)"),
                    ("rollback", "CP4: go back to the previously promoted version")):
        ru = rt.add_parser(op, help=hlp)
        ru.add_argument("--dry-run", action="store_true", help="print the steps without doing anything")
        ru.add_argument("--background", action="store_true", help="start detached and return at once (the app)")
    rt.add_parser("update-status", help="CP4: the progress of the last update or rollback")
    pa = sub.add_parser("principal-account", help="D166: the principal's own Claude config folder (account, settings)")
    pa.add_argument("op", choices=["prepare", "status"])
    pa.add_argument("--name", default="team")
    sp = sub.add_parser("supervisor").add_subparsers(dest="op", required=True)
    s1 = sp.add_parser("start"); s1.add_argument("id"); s1.add_argument("--runtime"); s1.add_argument("--wait", type=float, default=60)
    s2 = sp.add_parser("stop"); s2.add_argument("id"); s2.add_argument("--wait", type=float, default=120)
    s3 = sp.add_parser("status"); s3.add_argument("id")
    oc = sub.add_parser("orch"); oc.add_argument("id"); oc.add_argument("args", nargs=argparse.REMAINDER)
    sx = sub.add_parser("store").add_subparsers(dest="op", required=True)
    sc = sx.add_parser("check"); sc.add_argument("id")
    sr = sx.add_parser("reprocess"); sr.add_argument("id")
    rmx = sub.add_parser("remote", help="NEXUS Mobile remote gateway (D52): loopback only, off by default").add_subparsers(dest="op", required=True)
    rmx.add_parser("enable"); rmx.add_parser("disable"); rmx.add_parser("status")
    rp1 = rmx.add_parser("pair"); rp1.add_argument("--name", required=True); rp1.add_argument("--project", action="append", required=True)
    rp2 = rmx.add_parser("confirm"); rp2.add_argument("device"); rp2.add_argument("code")
    rmx.add_parser("pending", help="devices awaiting confirmation, with the code each phone shows (G6f)")
    rr = rmx.add_parser("renew", help="extend an active device's session (G6e)"); rr.add_argument("device")
    rdd = rmx.add_parser("device-days", help="device-session lifetime in days, 1..365 (G6e)"); rdd.add_argument("days", type=int)
    rp3 = rmx.add_parser("revoke"); rp3.add_argument("device")
    rp4 = rmx.add_parser("serve"); rp4.add_argument("--port", type=int, default=0); rp4.add_argument("--max-seconds", type=float, default=None)
    rmx.add_parser("tailnet-check", help="D133: verify the approved Tailscale route (read-only; disables on drift)")
    rmx.add_parser("tailnet-ack", help="D133: the owner acknowledges a route drift alert")
    rte = rmx.add_parser("tailnet-expect", help="D133: the approved mobile gateway port Serve must forward to")
    rte.add_argument("--port", type=int, required=True)
    rp4.add_argument("--static", default=None, help="directory of the built mobile web app (served at /app/)")
    rp4.add_argument("--host", action="append", default=[],
                     help="additional allowed Host name, e.g. the Tailscale Serve name <device>.<tailnet>.ts.net (D56)")
    apx = sub.add_parser("api").add_subparsers(dest="op", required=True)
    a1 = apx.add_parser("serve"); a1.add_argument("--port", type=int, default=0)
    a1.add_argument("--origin", action="append", default=[], help="extra allowed Origin (e.g. a dev server)")
    a1.add_argument("--max-seconds", type=float, default=None)
    apx.add_parser("stop")
    apx.add_parser("start", help="D99: start in the background on the service interpreter and keep it running")
    svx = sub.add_parser("service", help="D99: the interpreter NEXUS services run on").add_subparsers(dest="op", required=True)
    su = svx.add_parser("use-dedicated"); su.add_argument("--version")
    svx.add_parser("use-current"); svx.add_parser("show")
    kpx = sub.add_parser("keeper", help="D99: health monitoring and bounded automatic recovery").add_subparsers(dest="op", required=True)
    kr = kpx.add_parser("run"); kr.add_argument("--once", action="store_true")
    kpx.add_parser("enable"); kpx.add_parser("disable"); kpx.add_parser("status")
    pvx = sub.add_parser("provider", help="D148: provider holds (out of credit) and the owner's resume").add_subparsers(dest="op", required=True)
    pvx.add_parser("holds")
    pvr = pvx.add_parser("resume", help="owner only, audited: after a top-up, release the hold and the parked tasks")
    pvr.add_argument("provider"); pvr.add_argument("--reason", default="owner topped up")
    pvb = pvx.add_parser("balance", help="G7: ask DeepSeek for the balance with the stored key; writes a key-free file")
    pvb.add_argument("provider", choices=["deepseek"])
    pvm = pvx.add_parser("model", help="D193: which concrete model answers the DeepSeek alias; writes a key-free file")
    pvm.add_argument("provider", choices=["deepseek"])
    aut = sub.add_parser("autonomy", help="D139: pause or resume all autonomy (every project and principal)")
    aut.add_argument("op", choices=["pause", "resume", "status"]); aut.add_argument("--reason", default="")
    gtx = sub.add_parser("gate", help="D144: the full test gate, serially, under the host heavy lane").add_subparsers(dest="op", required=True)
    gr = gtx.add_parser("run"); gr.add_argument("--repo", default=".")
    gr.add_argument("--only", action="append", choices=list(GATE_STEPS), help="run only these steps (repeatable)")
    gr.add_argument("--max-cpu", type=float, help="opt-in: wait while the host CPU use is above this (%%); by default the gate adapts to load (D149)")
    gr.add_argument("--max-wait-min", type=float, help="give up after waiting this long (default 30)")
    gr.add_argument("--poll-s", type=float, default=30.0)
    gr.add_argument("--run-anyway", metavar="REASON", help="owner only, audited: do not wait for a busy CPU")
    gtx.add_parser("lane", help="who holds the host heavy lane and the project heavy lanes")
    gtx.add_parser("status", help="gates waiting, and why")
    gra = gtx.add_parser("run-anyway", help="owner only, audited: let the gates waiting on a busy CPU start")
    gra.add_argument("--reason", required=True)
    gmu = gtx.add_parser("mutate", help="D146: show each catalogued safety check FAILS against a broken implementation")
    gmu.add_argument("--repo", default="."); gmu.add_argument("--only", action="append")
    gmu.add_argument("--max-wait-min", type=float)
    aux = svx.add_parser("autostart", help="D123: start the keeper (and through it NEXUS) at Windows sign-in")
    aux.add_argument("state", choices=["on", "off", "status"])
    crx = sub.add_parser("credentials", help="D112: owner-entered provider keys (DPAPI, no echo, never printed)").add_subparsers(dest="op", required=True)
    cs = crx.add_parser("set"); cs.add_argument("name")
    cs.add_argument("--stdin", action="store_true", help="D123: read the key from standard input (the desktop app)")
    crx.add_parser("status"); crx.add_parser("services", help="D123: services that take a key, with presence")
    cr = crx.add_parser("remove"); cr.add_argument("name")
    ig = sub.add_parser("integrate", help="D102: merge a task branch into a target repository through the scope gate")
    ig.add_argument("project"); ig.add_argument("task")
    ig.add_argument("--into", help="target repository (default: the project repository's origin)")
    ig.add_argument("--dry-run", action="store_true")
    sub.add_parser("owner-action", help="FINISH_PLAN: one owner action from the app (JSON request on stdin)")
    th = sub.add_parser("terminal-host", help="D90: Low task-sandbox shell inside the desktop's pseudo console")
    th.add_argument("project"); th.add_argument("task")
    ns = ap.parse_args(argv)

    if ns.cmd == "probe":
        print(json.dumps(probe(), indent=2))
    elif ns.cmd == "terminal-host":
        import terminal_host
        refuse_inside_worker("start a terminal host")
        return terminal_host.main([ns.project, ns.task])
    elif ns.cmd == "host":
        import host
        if ns.op == "show":
            print(json.dumps(host.identity(data_root()), indent=2))
        else:
            prof = host.discover(data_root(), probe_versions=not ns.no_probe, probe_runtimes=not ns.no_probe)
            print(json.dumps(prof, indent=2) if ns.json else "\n".join(host.summary(prof)))
    elif ns.cmd == "security" and ns.area == "agent-python":
        import agentpython
        import tempfile
        refuse_inside_worker("manage the dedicated Python runtime")
        dl = Path(ns.downloads) if ns.downloads else Path(tempfile.gettempdir()) / f"nexus-python-{ns.version}"
        if ns.op == "provision":
            out = agentpython.provision(ns.version, dl)
        elif ns.op == "testenv":
            out = agentpython.make_testenv(ns.version, dl)
        else:
            out = agentpython.verify(agentpython.tools_root() / ns.version, full=ns.full)
        print(json.dumps(out, indent=2, default=str))
        return 0 if out.get("ok", True) else 4
    elif ns.cmd == "security" and ns.area == "host-labels":
        sys.path.insert(0, str(HERE))
        import hostlabels
        groups = ns.group or list(hostlabels.GROUPS)
        if ns.op == "status":  # counts only; never a path
            import lowil
            out = {g: {"folders": len(ts), "no_read_up": sum(1 for t in ts if hostlabels.has_nr(lowil.label_of(t)))}
                   for g in groups for ts in [hostlabels.targets(g, data_root())]}
        else:
            refuse_inside_worker("change host security labels")
            out = {g: (hostlabels.ensure(g, data_root()) if ns.op == "apply" else hostlabels.rollback(g, data_root()))
                   for g in groups}
        print(json.dumps(out, indent=2))
        return 0
    elif ns.cmd == "security" and ns.area == "agent-git":
        import agentgit
        refuse_inside_worker("manage the agent Git copy")
        if ns.op == "provision":
            out = agentgit.provision()
        else:
            d = agentgit.current()
            if d is None:
                raise SystemExit("no agent Git copy for the installed Git version; run: dcc security agent-git provision")
            out = agentgit.verify(d, full=ns.full) if ns.op == "verify" else {"removed": agentgit.prune(d.name)}
        print(json.dumps(out, indent=2))
        return 0 if out.get("ok", True) else 4
    elif ns.cmd == "security":
        import statelabels
        refuse_inside_worker("change security labels")
        root = Path(ns.root).resolve() if ns.root else data_root()
        if ns.op in ("apply", "rollback") and not ns.yes:
            raise SystemExit(f"labels {ns.op} changes the protection of {root}; repeat with --yes (D75)")
        if ns.op == "plan":
            out = statelabels.plan(root)
        elif ns.op == "apply":
            out = statelabels.apply(root)
        elif ns.op == "rollback":
            out = statelabels.rollback(root)
        else:
            import tempfile
            out = statelabels.verify(root, Path(tempfile.mkdtemp(prefix="nexus-label-probe-", dir=Path.home())))
        print(json.dumps(out, indent=2))
        return 0 if ns.op != "verify" or not out["exposed"] else 4
    elif ns.cmd == "project":
        if ns.op == "init":
            project_init(ns)
        elif ns.op == "list":
            ps = all_projects(include_archived=ns.all)
            if ns.json:
                print(json.dumps(ps, indent=2))
            for p in ([] if ns.json else ps):
                print(f"{p['id']:<20} {p['repo']}  base={p['base_branch']}  running={supervisor_info(p['id'])['running']}"
                      + ("  (archived)" if p.get("archived") else ""))
        elif ns.op == "validate":
            res = project_validate(ns.repo, ns.id)
            print(json.dumps(res, indent=2))
            return 0 if res["ok"] else 3
        elif ns.op in ("archive", "restore"):
            print(json.dumps(project_archive(ns.id, ns.op == "archive"), indent=2))
        else:
            print(json.dumps({"project": load_project(ns.id), "supervisor": supervisor_info(ns.id)}, indent=2))
    elif ns.cmd == "runtime":
        if ns.op == "snapshot":
            runtime_snapshot(Path(ns.source).resolve(), ns.ref)
        elif ns.op == "verify":
            runtime_verify(ns.id)
            print(f"runtime {ns.id} matches its manifest")
        elif ns.op == "promote":
            runtime_promote(ns.id, ns.skip_tests)
        elif ns.op in ("update", "rollback"):
            sys.path.insert(0, str(HERE))
            import nexusupdate
            plan = nexusupdate.UPDATE_STEPS if ns.op == "update" else nexusupdate.ROLLBACK_STEPS
            if ns.dry_run:
                print(json.dumps({"action": ns.op, "steps": [n for n, _ in plan]}, indent=2))
                return 0
            refuse_inside_worker(f"{ns.op} NEXUS")
            if ns.background:
                log = data_root() / "update" / f"{ns.op}.log"
                log.parent.mkdir(parents=True, exist_ok=True)
                pyw = Path(service_python()).with_name("pythonw.exe")
                argv = [str(pyw if pyw.is_file() else service_python()), str(Path(__file__).resolve()), "runtime", ns.op]
                # no window, detached, own process group; and out of the app's job so closing the app (which the
                # update asks the owner to do) never kills the update. A job that forbids breakaway: plain detach.
                base = (0x08000000 | 0x00000008 | 0x00000200) if sys.platform == "win32" else 0
                with open(log, "ab") as out:
                    for flags in ((base | 0x01000000, base) if sys.platform == "win32" else (0,)):
                        try:
                            subprocess.Popen(argv, env=_clean_env(), stdout=out, stderr=subprocess.STDOUT,
                                             stdin=subprocess.DEVNULL, cwd=str(data_root()), creationflags=flags)
                            break
                        except OSError:
                            if flags == base:
                                raise
                print(json.dumps({"started": ns.op}))
                return 0
            st = nexusupdate.run(data_root(), ns.op, update_steps(ns.op))
            print(json.dumps(st, indent=2))
            return 0 if st.get("state") == "succeeded" else 1
        elif ns.op == "update-status":
            sys.path.insert(0, str(HERE))
            import nexusupdate
            print(json.dumps(nexusupdate.read_status(data_root()), indent=2))
        else:
            cur = runtime_current()
            for d in sorted(runtime_root().glob("*/MANIFEST.json")) if runtime_root().is_dir() else []:
                m = read_json(d)
                print(f"{d.parent.name}{' *current' if d.parent.name == cur else ''}  created {m['created']}  ref {m['ref']}")
    elif ns.cmd == "principal-account":  # D166
        sys.path.insert(0, str(HERE))
        import principal_account
        if ns.op == "prepare":
            refuse_inside_worker("prepare the principal's Claude account folder")
            print(json.dumps(principal_account.prepare(data_root(), ns.name), indent=2))
        else:
            cfg = read_json(data_root() / "config.json") if (data_root() / "config.json").is_file() else {}
            d = cfg.get("principal_claude_config_dir")
            print(json.dumps({"folder": d, "exists": bool(d) and Path(d).is_dir(),
                              "signed_in": bool(d) and (Path(d) / ".credentials.json").is_file()}, indent=2))
    elif ns.cmd == "supervisor":
        if ns.op == "start":
            supervisor_start(ns.id, ns.runtime, ns.wait)
        elif ns.op == "stop":
            return 0 if supervisor_stop(ns.id, ns.wait) else 4
        else:
            print(json.dumps(supervisor_info(ns.id), indent=2))
    elif ns.cmd == "store":
        print(json.dumps(store_command(ns.op, ns.id), indent=2))
    elif ns.cmd == "remote":
        import gateway
        rs = gateway.RemoteState(data_root())
        import tailnet
        if ns.op in ("enable", "disable", "pair", "confirm", "revoke", "renew", "device-days", "tailnet-ack",
                     "tailnet-expect"):
            refuse_inside_worker(f"remote {ns.op}")  # D72 (review G2): agents cannot pair or enable devices
        if ns.op == "enable" and tailnet.alert(data_root()):
            raise SystemExit("refused: a Tailscale route drift alert is open (D133); review it with "
                             "`dcc remote tailnet-check`, fix the route, then `dcc remote tailnet-ack`")
        if ns.op in ("enable", "disable"):
            print(json.dumps(rs.set_enabled(ns.op == "enable")))
        elif ns.op == "tailnet-check":
            res = tailnet.check(tailnet.expected_port(data_root()))
            act = tailnet.enforce(data_root(), res, rs)
            print(json.dumps({**res, **act, "alert": tailnet.alert(data_root()),
                              "owner_verified_at_install": ["TS_DISABLE_PORTMAPPER=true for tailscaled",
                                                            "tailnet policy: phone -> desktop tcp:443 only; no funnel "
                                                            "nodeAttr; only the owner edits the policy"]}, indent=2))
        elif ns.op == "tailnet-ack":
            print(json.dumps({"acknowledged": tailnet.acknowledge(data_root())}))
        elif ns.op == "tailnet-expect":
            print(json.dumps(tailnet.set_expected_port(data_root(), ns.port)))
        elif ns.op == "status":
            st_ = rs.load()
            print(json.dumps({"enabled": st_.get("enabled", False), "devices": rs.devices(),
                              "pending_pairings": len(st_.get("pairings", {}))}, indent=2))
        elif ns.op == "pair":
            unknown = [p for p in ns.project if p not in {x["id"] for x in all_projects()}]
            if unknown:
                raise SystemExit(f"unknown project(s): {unknown}")
            print(json.dumps(rs.start_pairing(ns.name, ns.project), indent=2))
        elif ns.op == "confirm":
            print(json.dumps(rs.confirm_device(ns.device, ns.code)))
        elif ns.op == "pending":
            print(json.dumps(rs.pending_devices(), indent=2))
        elif ns.op == "renew":
            print(json.dumps(rs.renew(ns.device)))
        elif ns.op == "device-days":
            print(json.dumps(rs.set_device_days(ns.days)))
        elif ns.op == "revoke":
            print(json.dumps(rs.revoke(ns.device)))
        else:
            refuse_inside_worker("serve the remote gateway")
            bad = [h for h in ns.host if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,252}", h)]
            if bad:
                raise SystemExit(f"invalid --host {bad}")
            srv = gateway.GatewayServer(data_root(), ns.port, extra_hosts=tuple(ns.host),
                                        static_dir=Path(ns.static) if ns.static else None)
            print(f"NEXUS remote gateway on http://127.0.0.1:{srv.server_address[1]} (loopback only; enabled="
                  f"{rs.load().get('enabled', False)})", flush=True)
            end = time.time() + ns.max_seconds if ns.max_seconds else None
            t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
            t.start()
            try:
                while end is None or time.time() < end:
                    time.sleep(0.5)
            finally:
                srv.shutdown()
                srv.server_close()
    elif ns.cmd == "api":
        import api
        if ns.op == "serve":
            api.serve(data_root(), ns.port, origins=api.DEFAULT_ORIGINS + tuple(ns.origin),
                      max_seconds=ns.max_seconds)
        elif ns.op == "start":
            print(json.dumps(api_start(), indent=2))
        else:
            (data_root() / "api").mkdir(parents=True, exist_ok=True)
            (data_root() / "api" / "keep").unlink(missing_ok=True)  # an owner stop: the keeper leaves it stopped
            (data_root() / "api" / "STOP").write_text(now(), encoding="utf-8")
            print("API stop requested")
    elif ns.cmd == "service":
        if ns.op == "autostart":
            if ns.state != "status":
                refuse_inside_worker("change the sign-in start")
            print(json.dumps(autostart(ns.state), indent=2))
            return 0
        if ns.op == "show":
            sel = read_json(data_root() / "service.json") if (data_root() / "service.json").is_file() else "current"
            print(json.dumps({"python": service_python(), "selection": sel}, indent=2))
        else:
            out = service_use(ns.op == "use-dedicated", getattr(ns, "version", None))
            install_launcher()  # launcher.json follows the selection
            print(json.dumps(out, indent=2))
    elif ns.cmd == "gate":
        sys.path.insert(0, str(HERE))
        if ns.op == "lane":
            import hostlane
            print(json.dumps({"host": hostlane.holder(data_root()),
                              "projects": hostlane.project_heavy_holders(data_root())}, indent=2))
            return 0
        if ns.op == "status":
            print(json.dumps({"waiting": gates_waiting(), **gate_settings()}, indent=2))
            return 0
        if ns.op == "mutate":
            return gate_mutate(Path(git("rev-parse", "--show-toplevel", cwd=Path(ns.repo).resolve())).resolve(),
                               ns.only, ns.max_wait_min if ns.max_wait_min is not None else
                               gate_settings()["max_wait_min"])
        if ns.op == "run-anyway":
            refuse_inside_worker("override a waiting gate")  # D144: the owner's override; agents never use it
            print(json.dumps(gate_override(ns.reason), indent=2))
            return 0
        if ns.run_anyway:
            refuse_inside_worker("run a gate on a busy host")
        st = gate_settings()
        repo = Path(git("rev-parse", "--show-toplevel", cwd=Path(ns.repo).resolve())).resolve()
        code, rec = gate_run(repo, ns.only, ns.max_cpu if ns.max_cpu is not None else st["max_cpu"],
                             ns.max_wait_min if ns.max_wait_min is not None else st["max_wait_min"], ns.poll_s,
                             ns.run_anyway)
        print(json.dumps(rec, indent=2))
        return code
    elif ns.cmd == "provider":
        sys.path.insert(0, str(HERE))
        import credit
        if ns.op == "holds":
            print(json.dumps({"holds": credit.holds(data_root())}, indent=2))
            return 0
        if ns.op == "balance":  # G7: the key is used here, in the launcher, never in the API process (R22GO)
            print(json.dumps(provider_balance(data_root())))
            return 0
        if ns.op == "model":  # D193: same rule as balance
            print(json.dumps(provider_model_probe(data_root())))
            return 0
        refuse_inside_worker("resume a provider")  # D148: the owner's action after a top-up
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", ns.provider):
            raise SystemExit("invalid provider name")
        print(json.dumps(credit.release(data_root(), ns.provider, ns.reason), indent=2))
        return 0
    elif ns.cmd == "autonomy":
        if ns.op != "status":
            refuse_inside_worker(f"{ns.op} all autonomy")  # D139: the owner's switch; agents never flip it
        print(json.dumps(autonomy(ns.op, ns.reason), indent=2))
    elif ns.cmd == "keeper":
        kd = keeper_dir()
        if ns.op == "run":
            refuse_inside_worker("run the keeper")
            return keeper_run(ns.once)
        if ns.op in ("enable", "disable"):
            refuse_inside_worker(f"{ns.op} the keeper")
            kd.mkdir(parents=True, exist_ok=True)
            if ns.op == "enable":
                (kd / "enabled").write_text(now(), encoding="utf-8")
                (kd / "STOP").unlink(missing_ok=True)
                print(json.dumps({"enabled": True, "started": keeper_ensure()}, indent=2))
            else:
                (kd / "enabled").unlink(missing_ok=True)
                (kd / "STOP").write_text(now(), encoding="utf-8")
                print(json.dumps({"enabled": False}, indent=2))
        else:
            st = read_json(kd / "status.json") if (kd / "status.json").is_file() else {}
            print(json.dumps({"enabled": (kd / "enabled").exists(), "running": keeper_alive(), **st}, indent=2))
    elif ns.cmd == "credentials":
        sys.path.insert(0, str(HERE))
        import credstore
        if ns.op == "status":
            print(json.dumps({"credentials": credstore.status(data_root())}, indent=2))
            return 0
        if ns.op == "services":
            print(json.dumps({"services": credstore.services(data_root())}, indent=2))
            return 0
        refuse_inside_worker(f"{ns.op} a provider credential")
        if ns.op == "remove":
            print(json.dumps({"name": ns.name, "removed": credstore.remove(data_root(), ns.name)}))
            return 0
        if ns.stdin:  # D123: the app pipes the key; it never appears in argv, the API, a command record or a log
            secret = sys.stdin.readline().rstrip(chr(13) + chr(10))
        else:
            import getpass
            secret = getpass.getpass(f"Paste the {ns.name} key (input is hidden; press Enter): ")
        try:
            out = credstore.set_secret(data_root(), ns.name, secret)
        except ValueError as exc:
            print(f"refused: {exc}")
            return 2
        finally:
            secret = None  # noqa: F841 - drop the reference
        print(json.dumps(out))
    elif ns.cmd == "owner-action":  # the desktop's owner_action; the request comes on stdin, never argv
        sys.path.insert(0, str(HERE))
        import owner_action
        refuse_inside_worker("run an owner action")
        try:
            req = json.loads(sys.stdin.read(65536) or "{}")
        except ValueError:
            req = {}
        print(json.dumps(owner_action.run(data_root(), req if isinstance(req, dict) else {})))
    elif ns.cmd == "integrate":
        sys.path.insert(0, str(HERE))
        import integrate as ig_mod
        refuse_inside_worker("integrate a task")
        proj = load_project(ns.project)
        cfg = read_json(project_dir(ns.project) / "command_center.json")
        repo = Path(cfg.get("repo") or proj.get("repo"))
        into = Path(ns.into) if ns.into else Path(git("remote", "get-url", "origin", cwd=repo))
        try:
            out = ig_mod.integrate(project_dir(ns.project) / "state" / "tasks.json", repo, into, ns.task,
                                   dry_run=ns.dry_run)
        except ig_mod.Refused as exc:
            print(f"refused: {exc}")
            return 5
        print(json.dumps(out, indent=2))
    elif ns.cmd == "orch":
        args = ns.args[1:] if ns.args[:1] == ["--"] else ns.args
        return run_orch(ns.id, args)
    return 0


if __name__ == "__main__":
    import nowindow  # D201: every spawn of this process is windowless and runaway-guarded
    nowindow.install()
    sys.exit(main())
