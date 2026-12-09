"""D114 (owner mandate RGSEARCH): the NEXUS Kilo path-boundary plugin refuses recursive searches of broad roots, calls
from an incorrect working directory and any access inside protected user trees, in JavaScript only (no Python), and
lets legitimate project work through (D26). The plugin runs under Node exactly as Kilo loads it (its hook is called);
profile paths are synthetic (C:/Users/tester) and nothing is ever enumerated."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1] / "src" / "command_center" / "kilo_plugins" / "nexus-path-boundary.js"
NODE = shutil.which("node") or str(Path.home() / "nodejs" / "node.exe")
pytestmark = pytest.mark.skipif(not Path(NODE).exists() and not shutil.which("node"), reason="node not available")

DRIVER = r"""
import { pathToFileURL } from "node:url"
const [plugin] = process.argv.slice(2)
const cases = JSON.parse(await new Promise((ok) => { let s = ""; process.stdin.on("data", (d) => s += d); process.stdin.on("end", () => ok(s)) }))
const mod = await import(pathToFileURL(plugin).href)
if (Object.keys(mod).length !== 1) throw new Error("only the plugin may be exported: " + Object.keys(mod))
const out = []
for (const c of cases) {
  const hooks = await mod.NexusPathBoundary({ directory: c.directory })
  try { await hooks["tool.execute.before"]({ tool: c.tool }, { args: c.args }); out.push(null) }
  catch (e) { out.push(String(e.message)) }
}
console.log(JSON.stringify(out))
"""

PROFILE = "C:/Users/tester"


def run(cases, plugin=PLUGIN, tmp=None):
    driver = Path(tmp) / "driver.mjs"
    driver.write_text(DRIVER, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("ONEDRIVE")}
    r = subprocess.run([NODE, str(driver), str(plugin)], input=json.dumps(cases), capture_output=True, text=True,
                       timeout=60, env=env)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_the_incident_and_its_variants_are_refused(tmp_path):
    proj = tmp_path / "proj"
    (proj / "src").mkdir(parents=True)
    nested = f"{PROFILE}/Build/Formatting/tools"
    cases = [
        ("grep", {"pattern": "CONTENT-FREE GUARD unavailable", "path": PROFILE}, str(proj)),     # the incident
        ("grep", {"pattern": "x"}, PROFILE),                                     # incorrect working directory
        ("read", {"filePath": "README.md"}, "C:\\"),                             # session at a drive root
        ("list", {"path": "/c/Users"}, str(proj)),                               # Git Bash form, Users folder
        ("grep", {"pattern": "x", "path": "..\\..\\.."}, nested),                # traversal to the profile root
        ("glob", {"pattern": f"{PROFILE}/**/*.docx"}, str(proj)),
        ("glob", {"pattern": "**/*", "path": "D:\\"}, str(proj)),
        ("grep", {"pattern": "x", "path": "\\\\?\\C:\\Users\\tester"}, str(proj)),
        ("grep", {"pattern": "x", "path": "~"}, str(proj)),
        ("read", {"filePath": f"{PROFILE}/OneDrive - Corp/Contract.docx"}, str(proj)),
        ("write", {"filePath": "C:\\Users\\tester\\Documents\\a.txt", "content": "x"}, str(proj)),
        ("bash", {"command": f'rg "CONTENT-FREE GUARD unavailable" {PROFILE}'}, str(proj)),
        ("bash", {"command": 'rg -n secret "C:\\Users\\tester"'}, str(proj)),
        ("bash", {"command": "Get-ChildItem -Recurse ~ -Filter *.pdf"}, str(proj)),
        ("bash", {"command": "Get-ChildItem -Recurse $env:USERPROFILE"}, str(proj)),
        ("bash", {"command": "dir /s /b C:"}, str(proj)),
        ("bash", {"command": "git status", "workdir": PROFILE}, str(proj)),
        ("bash", {"command": "rg x ..\\..\\.."}, nested),
        ("bash", {"command": f'type "{PROFILE}/OneDrive - Corp/notes.txt"'}, str(proj)),
        ("lsp", {"filePath": f"{PROFILE}/Desktop/x.py"}, str(proj)),
    ]
    out = run([{"tool": t, "args": a, "directory": d} for t, a, d in cases], tmp=tmp_path)
    assert len(out) == len(cases)
    for (t, a, d), why in zip(cases, out):
        assert why and why.startswith("NEXUS path boundary"), (t, a, d, why)


@pytest.mark.needs_medium
def test_a_junction_to_a_broad_root_is_resolved_and_refused(tmp_path):
    import _winapi
    proj = tmp_path / "proj"
    proj.mkdir()
    link = proj / "innocent"
    target = os.environ.get("SystemDrive", "C:") + "\\Users"
    _winapi.CreateJunction(target, str(link))
    try:
        out = run([{"tool": "grep", "args": {"pattern": "x", "path": str(link)}, "directory": str(proj)},
                   {"tool": "bash", "args": {"command": "rg x innocent", "workdir": str(link)}, "directory": str(proj)},
                   {"tool": "grep", "args": {"pattern": "x"}, "directory": str(link)}], tmp=tmp_path)
    finally:
        os.rmdir(link)   # removes the junction only; never let a tree walker follow it
    assert all(w and "Users folder" in w for w in out), out


def test_legitimate_project_work_passes(tmp_path):
    proj = tmp_path / "proj"
    (proj / "src").mkdir(parents=True)
    (proj / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    done = f"{PROFILE}/.dcc/projects/p/state/done/T1.json"
    cases = [
        ("grep", {"pattern": "x"}, str(proj)),
        ("grep", {"pattern": "x", "path": "src"}, str(proj)),
        ("grep", {"pattern": "x", "path": str(proj)}, str(proj)),
        ("glob", {"pattern": "**/*.py"}, str(proj)),
        ("list", {}, str(proj)),
        ("read", {"filePath": str(proj / "src" / "a.py")}, str(proj)),
        ("edit", {"filePath": "src/a.py", "oldString": "1", "newString": "2"}, str(proj)),
        ("write", {"filePath": done, "content": "{}"}, str(proj)),                # the done file outside the worktree
        ("read", {"filePath": f"{PROFILE}/.config/kilo/kilo.jsonc"}, str(proj)),  # one named file, not a search
        ("bash", {"command": "python -m pytest -q"}, str(proj)),
        ("bash", {"command": "rg -n TODO src"}, str(proj)),
        ("bash", {"command": "dir /s /b"}, str(proj)),
        ("bash", {"command": f'git -C "{PROFILE}/Build/proj" status'}, str(proj)),
        ("bash", {"command": f"python {PROFILE}/.nexus-tools/x.py --check"}, str(proj)),
        ("webfetch", {"url": "https://example.com"}, PROFILE),                   # not a filesystem tool
        ("grep", {"pattern": "x", "path": f"{PROFILE}/Build/OneDriveSync-notes"}, str(proj)),  # name only in a project
    ]
    out = run([{"tool": t, "args": a, "directory": d} for t, a, d in cases], tmp=tmp_path)
    assert len(out) == len(cases)
    for (t, a, d), why in zip(cases, out):
        assert why is None, (t, a, d, why)


def test_owner_authorized_external_path_and_unauthorizable_roots(tmp_path):
    pdir = tmp_path / "plugin"
    pdir.mkdir()
    plugin = pdir / PLUGIN.name
    shutil.copy(PLUGIN, plugin)
    (pdir / "nexus-path-boundary.allow.json").write_text(json.dumps(
        {"allow": [f"{PROFILE}/Documents/Shared project", PROFILE, "C:/"]}), encoding="utf-8")
    proj = tmp_path / "proj"
    proj.mkdir()
    out = run([{"tool": "grep", "args": {"pattern": "x", "path": f"{PROFILE}/Documents/Shared project"},
                "directory": str(proj)},
               {"tool": "read", "args": {"filePath": f"{PROFILE}/Documents/Shared project/a.txt"},
                "directory": str(proj)},
               {"tool": "read", "args": {"filePath": f"{PROFILE}/Documents/other.txt"}, "directory": str(proj)},
               {"tool": "grep", "args": {"pattern": "x", "path": PROFILE}, "directory": str(proj)},
               {"tool": "grep", "args": {"pattern": "x", "path": "C:/"}, "directory": str(proj)}],
              plugin=plugin, tmp=tmp_path)
    assert out[0] is None and out[1] is None
    assert all(w and w.startswith("NEXUS path boundary") for w in out[2:]), out


def test_an_internal_error_fails_closed(tmp_path):
    """D146: an input that really throws inside the plugin (a session directory that cannot be turned into text) is
    refused; the same call with a normal directory runs. (Before D146 the input was simply allowed and the assertion
    accepted that, so the fail-closed branch was never exercised.)"""
    out = run([{"tool": "grep", "args": {"pattern": "x", "path": "src"}, "directory": {"toString": None}},
               {"tool": "grep", "args": {"pattern": "x", "path": "src"}, "directory": str(tmp_path)}], tmp=tmp_path)
    assert len(out) == 2
    assert out[0] is not None and out[0].startswith("NEXUS path boundary: internal error") and "fail closed" in out[0]
    assert out[1] is None                                                 # legitimate path (D26)


def test_every_nexus_kilo_worker_config_carries_the_boundary(tmp_path):
    import localroute
    import orch
    import path_boundary
    url = path_boundary.plugin_url()
    assert path_boundary.PLUGIN.is_file() and url.startswith("file:///") and url.endswith("nexus-path-boundary.js")
    assert orch.mode1_kilo_config("deepseek/deepseek-flash")["plugin"][0] == url        # restricted workers
    assert orch.acp_kilo_config("deepseek/deepseek-flash")["plugin"][0] == url          # ACP runs
    assert localroute.kilo_config("ollama/m", {})["plugin"][0] == url                   # local routes
    overlay = json.loads(path_boundary.write_overlay(tmp_path / "o.json").read_text(encoding="utf-8"))
    assert overlay["plugin"] == [url] and set(overlay) == {"$schema", "plugin"}         # mode0: adds only the plugin
    assert path_boundary.with_boundary({"plugin": [url, "x"]})["plugin"] == [url, "x"]  # never duplicated


def test_external_allowlist_denies_everything_but_nexus_paths(tmp_path):
    """D119 (R18A R2): the per-run external_directory rules: deny by default; allow the done file, the lane locks and
    their queues, the NEXUS module folder, the privacy guard, the dedicated Python and temp (the legitimate paths)."""
    import path_boundary
    locks = tmp_path / "locks"
    rules = path_boundary.external_allowlist(tmp_path / "state" / "done" / "T1.json",
                                             [locks / "HEAVY.lock", locks / "NATIVE.lock"], tmp_path / "src",
                                             tmp_path / "privacy", tmp_path / "py", str(tmp_path / "tmp"))
    p = lambda x: (tmp_path / x).as_posix()
    assert rules["*"] == "deny"
    for allowed in (p("state/done/T1.json"), p("state/done") + "/*", p("locks/HEAVY.lock"), p("locks/HEAVY.queue") + "/*",
                    p("locks/NATIVE.queue") + "/*", p("src") + "/*", p("privacy") + "/*", p("py") + "/*",
                    p("tmp") + "/*"):
        assert rules.get(allowed) == "allow", allowed
    assert all(v == "allow" for k, v in rules.items() if k != "*")
    out = json.loads(path_boundary.write_overlay_with(tmp_path / "o.json", rules).read_text(encoding="utf-8"))
    assert out["permission"]["external_directory"] == rules and out["plugin"] == [path_boundary.plugin_url()]
    off = json.loads(path_boundary.write_overlay_with(tmp_path / "o2.json", None).read_text(encoding="utf-8"))
    assert "permission" not in off                                       # default: the owner's setting is unchanged


def test_d133_agents_may_not_run_the_tailscale_cli(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    cases = [("bash", {"command": "tailscale serve status"}, True),
             ("bash", {"command": r'"C:\Program Files\Tailscale\tailscale.exe" funnel 443 on'}, True),
             ("bash", {"command": r'C:\tools\tailscale.exe up'}, True),        # the .exe form, outside a Tailscale folder
             ("bash", {"command": "npm test && tailscale up"}, True),
             ("bash", {"command": "git status"}, False),
             ("bash", {"command": "cat docs/tailscale.md"}, False)]
    out = run([{"tool": t, "args": a, "directory": str(proj)} for t, a, _ in cases], tmp=tmp_path)
    assert len(out) == len(cases)
    for (t, a, refused), why in zip(cases, out):
        assert (why is not None and "tailscale CLI" in why) if refused else why is None, (a, why)
