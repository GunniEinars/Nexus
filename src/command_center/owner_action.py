"""Owner actions from the desktop app (FINISH_PLAN contracts G3/G4/G5; Tauri `owner_action`).

The launcher reads `{"action", "project_id", "args"}` as JSON on standard input (never argv, so no value becomes an
option) and prints an `OwnerActionResult` (`{"ok", "message", "details"}`). Only the owner starts these, from the
app, after a confirmation the app shows; NEXUS's agents never call them. Every call is audited in
`<data root>/owner-actions.jsonl` (action, project, outcome; never a secret).

* `merge_integration`: merge the project's integration branch into `main` with `integrate_flow` (never overwrites:
  refused on conflicts, on a dirty checked-out `main`, or when `main` moved since the owner looked).
* `push_main`: `git push <remote> main` in the owner's repository: never forced, never another branch; sign-in is
  Git Credential Manager's (no token is stored or seen here). Refused unless main is strictly ahead of its upstream.
* `switch_claude_account`: point the principal at another signed-in account folder (D166; global setting).
* `create_project`: not available yet (refused with a plain reason) until its security review (D168-6) is done.
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ACTIONS = ("merge_integration", "push_main", "switch_claude_account", "create_project")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _result(ok: bool, message: str, **details) -> dict:
    return {"ok": ok, "message": message, "details": details}


def _git(repo: Path, *args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _project(root: Path, pid: str) -> tuple[Path, str]:
    if not isinstance(pid, str) or not ID_RE.match(pid):
        raise ValueError("invalid project id")
    d = root / "projects" / pid
    try:
        cfg = json.loads((d / "command_center.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("no such project") from None
    repo, base = cfg.get("repo"), cfg.get("base_branch") or "main"
    if not isinstance(repo, str) or not repo:
        raise ValueError("this project has no repository on record")
    return Path(repo), base


def merge_integration(root: Path, pid: str, args: dict) -> dict:
    import integrate_flow
    repo, base = _project(root, pid)
    if base == "main":
        return _result(False, "NEXUS merges this project's work straight into main; there is nothing to merge.")
    expected = args.get("expected_main")
    if expected is not None and not (isinstance(expected, str) and re.fullmatch(r"[0-9a-f]{7,40}", expected)):
        return _result(False, "invalid expected main commit")
    if isinstance(expected, str) and len(expected) < 40:
        r = _git(repo, "rev-parse", "--verify", "--quiet", expected + "^{commit}")
        expected = r.stdout.strip() or expected
    name = _git(repo, "config", "user.name").stdout.strip() or "NEXUS owner"
    email = _git(repo, "config", "user.email").stdout.strip() or "owner@localhost"
    out = integrate_flow.merge(repo, base, "main", message=f"Merge {base} into main (owner, from NEXUS)",
                               author_name=name, author_email=email, committer_name=name, committer_email=email,
                               trailers={"NEXUS-Action": "owner merge from the app"}, expected_main=expected)
    if out.get("merged"):
        return _result(True, f"Merged {base} into main.", commit=out.get("commit") or out.get("head"))
    conflicts = out.get("conflicts") or []
    if conflicts:
        return _result(False, f"Not merged: {len(conflicts)} file(s) changed both on main and by NEXUS. Ask the "
                              "principal to update the integration branch first.", conflicts=conflicts)
    return _result(False, "Not merged: " + str(out.get("reason") or "refused"))


def push_main(root: Path, pid: str, args: dict) -> dict:
    repo, _ = _project(root, pid)
    up = _git(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "main@{upstream}")
    if up.returncode != 0 or "/" not in up.stdout.strip():
        return _result(False, "main has no upstream branch to push to; set one up in Git first.")
    remote, rbranch = up.stdout.strip().split("/", 1)
    if rbranch != "main":
        return _result(False, f"main's upstream is {up.stdout.strip()}, not {remote}/main; push it yourself.")
    counts = _git(repo, "rev-list", "--left-right", "--count", "main@{upstream}...main").stdout.split()
    if len(counts) != 2:
        return _result(False, "could not compare main with its upstream")
    behind, ahead = int(counts[0]), int(counts[1])
    if behind:
        return _result(False, f"main is {behind} commit(s) behind {remote}/main; pull first (nothing was pushed).")
    if not ahead:
        return _result(False, "Nothing to push: main has no new commits.")
    r = _git(repo, "push", remote, "refs/heads/main:refs/heads/main", timeout=300)
    if r.returncode != 0:
        return _result(False, "Push failed: " + (r.stderr.strip().splitlines() or ["git refused"])[-1][:300])
    return _result(True, f"Pushed {ahead} commit(s) to {remote}/main.", remote=remote, commits=ahead)


def switch_claude_account(root: Path, pid: str | None, args: dict) -> dict:
    name = args.get("name")
    if not isinstance(name, str) or not NAME_RE.match(name):
        return _result(False, "invalid account name")
    folder = root / "claude" / name
    if not folder.is_dir():
        return _result(False, f"No account folder named {name}.")
    if not (folder / ".credentials.json").is_file():  # existence only; never read
        return _result(False, f"The {name} account is not signed in yet.")
    cfg_file = root / "config.json"
    try:
        cfg = json.loads(cfg_file.read_text(encoding="utf-8")) if cfg_file.is_file() else {}
    except ValueError:
        return _result(False, "NEXUS's settings file is unreadable; nothing was changed.")
    before = cfg.get("principal_claude_config_dir")
    cfg["principal_claude_config_dir"] = str(folder)
    tmp = cfg_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    tmp.replace(cfg_file)
    return _result(True, f"The principal now uses the {name} account from its next activation.",
                   before=before, after=str(folder))


PROJECT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")
URL_RE = re.compile(r"^(https://[A-Za-z0-9._~:/?#@!$&'()*+,;=%-]+|git@[A-Za-z0-9.-]+:[A-Za-z0-9._/-]+)$")
DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/][^\x00-\x1f]{0,1000}$")


def _register(root: Path, **kw) -> str | None:
    """`dcc project init` in this process (the launcher's own function): None when registered, else the reason.
    Its progress print is captured so the owner action's JSON answer stays clean."""
    import argparse
    import contextlib
    import io
    import os
    import dcc
    old = os.environ.get("DCC_DATA_ROOT")
    os.environ["DCC_DATA_ROOT"] = str(root)
    ns = argparse.Namespace(worker_command=None, architect_command=None, cargo=False,
                            security_profile="restricted-workers", **kw)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            dcc.project_init(ns)
        return None
    except SystemExit as exc:
        return str(exc.code)[:300]
    finally:
        if old is None:
            os.environ.pop("DCC_DATA_ROOT", None)
        else:
            os.environ["DCC_DATA_ROOT"] = old


def create_project(root: Path, pid: str | None, args: dict) -> dict:
    """R1/R1c (G4): register an existing repository, clone a URL, or create a brand-new project, then register it
    with an integration branch (default `nexus/integration`, created from the current branch when missing), the
    owner's build/test commands and, when asked, the automatic principal. GitHub repository creation (D168-6) is not
    available yet and is refused before anything is created."""
    import newproject
    mode, new_id = args.get("mode"), args.get("id")
    if mode not in ("existing", "clone", "new"):
        return _result(False, "choose: an existing folder, a clone of a URL, or a brand-new project")
    if not isinstance(new_id, str) or not PROJECT_ID_RE.match(new_id):
        return _result(False, "project id: 2-40 lower-case letters, digits and '-', starting with a letter or digit")
    if args.get("github_private_repo"):
        return _result(False, "Creating a GitHub repository from NEXUS is not available yet; create it on GitHub "
                              "and use 'clone', or add the remote yourself later. Nothing was created.")
    integ = args.get("integration_branch") or "nexus/integration"
    if not isinstance(integ, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}", integ) or ".." in integ:
        return _result(False, "invalid integration branch name")
    cmds = {k: args.get(k) for k in ("build_command", "test_command")}
    for k, v in cmds.items():
        if v is not None and (not isinstance(v, str) or len(v) > 500 or any(c in v for c in "\r\n\0")):
            return _result(False, f"invalid {k.replace('_', ' ')}")
    name = args.get("name")
    if mode == "existing":
        path = args.get("path")
        if not isinstance(path, str) or not DRIVE_RE.match(path) or not Path(path).is_dir():
            return _result(False, "choose an existing folder (a full path such as C:\\Users\\you\\Build\\app)")
        repo = Path(path)
        if _git(repo, "rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
            return _result(False, "that folder is not a Git repository; use 'brand-new' to start one")
    else:
        parent = args.get("parent")
        if not isinstance(parent, str) or not DRIVE_RE.match(parent) or not Path(parent).is_dir():
            return _result(False, "choose an existing parent folder for the new project")
        if not isinstance(name, str):
            return _result(False, "choose a folder name for the project")
        problems = newproject.validate(Path(parent), name)
        if problems:
            return _result(False, " ".join(problems))
        repo = Path(parent) / name
        if mode == "clone":
            url = args.get("url")
            if not isinstance(url, str) or not URL_RE.match(url):
                return _result(False, "the URL must start with https:// or git@ (Git Credential Manager signs in)")
            r = subprocess.run(["git", "clone", "--", url, str(repo)], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=900,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode != 0:
                return _result(False, "Clone failed: " + (r.stderr.strip().splitlines() or ["git refused"])[-1][:300])
        else:
            gname = _git(Path(parent), "config", "--global", "user.name").stdout.strip() or "NEXUS owner"
            gmail = _git(Path(parent), "config", "--global", "user.email").stdout.strip() or "owner@localhost"
            template = args.get("template") or "generic"
            try:
                newproject.create(Path(parent), name, template=template, author_name=gname, author_email=gmail)
            except Exception as exc:  # noqa: BLE001 - ProjectRefused / ProjectCreationFailed carry plain reasons
                return _result(False, "Not created: " + str(exc)[:300])
    if _git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{integ}").returncode != 0:
        r = _git(repo, "branch", integ)
        if r.returncode != 0:
            return _result(False, f"could not create the branch {integ}: {r.stderr.strip()[:200]}", path=str(repo))
    why = _register(root, id=new_id, repo=str(repo), base=integ, name=name if isinstance(name, str) and name else None,
                    worker_model="deepseek/deepseek-flash", architect_model="opus", max_workers=2)
    if why:
        return _result(False, "Not registered: " + why, path=str(repo))
    cfg_file = root / "projects" / new_id / "command_center.json"
    cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
    for k, v in cmds.items():
        if v:
            cfg[k] = v
    if args.get("auto_principal"):
        cfg.setdefault("runtime", {})["auto_architect"] = True
    tmp = cfg_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    tmp.replace(cfg_file)
    return _result(True, f"Project {new_id} is ready: NEXUS's work will land on {integ} in {repo}.",
                   path=str(repo), integration_branch=integ, auto_principal=bool(args.get("auto_principal")))


HANDLERS = {"merge_integration": merge_integration, "push_main": push_main,
            "switch_claude_account": switch_claude_account, "create_project": create_project}


def run(root: Path, request: dict) -> dict:
    """Validate, run and audit one owner action. Never raises; the audit line is written in every case."""
    action, pid, args = request.get("action"), request.get("project_id"), request.get("args")
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            args = None
    try:
        if action not in HANDLERS:
            res = _result(False, "unknown owner action")
        elif not isinstance(args, dict):
            res = _result(False, "invalid arguments")
        else:
            res = HANDLERS[action](root, pid, args)
    except ValueError as exc:
        res = _result(False, str(exc))
    except Exception as exc:  # noqa: BLE001 - the owner gets a plain failure, never a traceback
        res = _result(False, f"failed: {type(exc).__name__}")
    try:
        with open(root / "owner-actions.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"time_utc": _now(), "action": str(action)[:40], "project": str(pid)[:64],
                                "ok": res["ok"], "message": res["message"][:300]}) + "\n")
    except OSError:
        pass
    return res
