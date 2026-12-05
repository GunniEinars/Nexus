"""Native qualification of W3 capture (D58) with the repository code: an isolated scratch project (principal disabled,
no workers), the NEXUS release build launched through native.py on the native lane, then the owner commands
visual_capture -> visual_feedback executed by an in-process supervisor tick. Closes the instance gracefully."""
import json
import os
import sys
import time
from pathlib import Path

import tempfile

REPO = Path(__file__).resolve().parents[3]  # D72 (G15b): no workstation-specific path
sys.path.insert(0, str(REPO / "src" / "command_center"))
root = Path(os.environ.get("QUAL_ROOT") or Path(tempfile.gettempdir()) / "nexus-qualw3")  # disposable project root
root.mkdir(exist_ok=True)
# Any registered scratch project supplies repo/interpreter paths; it is not modified.
toy = json.loads((Path.home() / ".dcc/projects" / os.environ.get("QUAL_SOURCE_PROJECT", "toy-calc") / "command_center.json").read_text(encoding="utf-8"))
cfg = {k: toy[k] for k in ("repo", "base_branch", "main_checkout", "python", "worker_command", "architect_command")}
cfg.update({"event_store": True, "project_id": "qual-w3", "scheduler_authority": "sqlite", "root": str(root), "state_dir": "state", "worktree_parent": "worktrees", "worktree_prefix": "wt-",
            "runtime": {"model": "deepseek/deepseek-flash", "architect_model": "opus", "max_workers": 0,
                        "auto_architect": False, "event_store": True, "project_id": "qual-w3",
                        "scheduler_authority": "sqlite", "tick_seconds": 15}})
(root / "command_center.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
os.environ["ADCC_CONFIG"] = str(root / "command_center.json")
for k in ("ADCC_TASK_ID", "ADCC_ROLE", "DCC_TASK_ID", "DCC_ROLE"):
    os.environ.pop(k, None)

import orch  # noqa: E402
import native  # noqa: E402
import capture  # noqa: E402
import store  # noqa: E402


def om(argv):
    try:
        orch.main(argv)
    except SystemExit:
        pass


orch.configure(root / "command_center.json")
orch.ensure_dirs()
results = []


def step(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def command(kind, args, cid):
    om(["command", kind, "--args", json.dumps(args), "--id", cid])
    for _ in range(10):
        orch.tick(orch.config())
        s = store.Store(orch.STATE / "dcc.sqlite3", "qual-w3")
        try:
            c = s.get_command(cid)
        finally:
            s.close()
        if c and c["state"] in ("succeeded", "failed", "rejected"):
            return c
        time.sleep(1)
    return c


c = command("visual_capture", {}, "q-cap-0")
step("capture refused before any launched instance", c["state"] == "rejected", json.dumps(c["result"])[:160])
om(["heavy", "acquire", "--package", "QUALW3", "--lane", "native", "--summary", "W3 capture qualification"])
exe = str(REPO / "apps/desktop/src-tauri/target/release/dcc-desktop.exe")
rc = native.launch("QUALW3", "W3 capture qualification", None, 120, [exe])
step("NEXUS release build launched on the native lane", rc == 0, f"rc={rc}")
try:
    time.sleep(6)  # let the startup splash finish
    c = command("visual_capture", {"instance": "QUALW3", "label": "qualification"}, "q-cap-1")
    ok = c["state"] == "succeeded"
    step("supervisor captured the launched instance", ok, json.dumps(c["result"])[:300])
    if ok:
        cap = c["result"]["captures"][0]
        meta = capture.load_meta(orch.STATE, cap)
        w, h, px = capture.decode_png((orch.STATE / "visual" / f"{cap}.png").read_bytes())
        distinct = len(set(bytes(px[i:i + 3]) for i in range(0, len(px), 3 * 97)))
        step("capture has real content at physical size", w > 600 and h > 400 and distinct > 20,
             f"{w}x{h}, {distinct} distinct sampled colours, title={meta.get('window_title')!r}, rev={meta.get('source_revision')}")
        anns = [{"kind": "box", "x": 0.02, "y": 0.02, "w": 0.2, "h": 0.08, "text": "Brand mark"},
                {"kind": "arrow", "x": 0.6, "y": 0.6, "x2": 0.45, "y2": 0.45, "text": "Main content"},
                {"kind": "note", "x": 0.9, "y": 0.05, "text": "Window controls"}]
        c = command("visual_feedback", {"capture": cap, "annotations": anns, "note": "Qualification only."}, "q-fb-1")
        step("annotated feedback delivered as an owner message", c["state"] == "succeeded", json.dumps(c["result"])[:200])
        print("ORIGINAL", orch.STATE / "visual" / f"{cap}.png")
        if c["state"] == "succeeded":
            print("ANNOTATED", orch.STATE / "visual" / c["result"]["annotated"])
            print("MESSAGE", orch.STATE / "missions" / f"{c['result']['message_id']}.md")
finally:
    rc = native.close("QUALW3")
    step("instance closed gracefully", rc == 0, f"rc={rc}")
    om(["heavy", "release", "--package", "QUALW3", "--lane", "native"])
    c = command("visual_capture", {"instance": "QUALW3"}, "q-cap-2")
    step("closed instance can no longer be captured", c["state"] == "rejected", json.dumps(c["result"])[:120])
print(f"\n{sum(results)}/{len(results)} passed")
