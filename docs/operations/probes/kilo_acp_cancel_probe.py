"""Bounded Kilo ACP cancellation qualification (owner-authorized, REC section 4).
Phase 'discover' spends no model tokens (initialize + session/new only).
Phase 'cancel' sends one prompt, cancels in-band after the first agent activity, then checks the session still answers.
The kilo process runs inside a NEXUS-owned Job Object (D34); terminating the job is the fallback only."""
import json
import os
import queue
import subprocess
import sys
from pathlib import Path
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src" / "command_center"))  # D72 (G15b)
import host  # noqa: E402
from ownedjob import OwnedJob  # noqa: E402

KILO = next(c["path"] for c in host.candidates(host.load_rules(None)["kilo"]) if c["auto_select"])  # D72 (G15b): discovered, not hardcoded
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(HERE, "repo")
WANT_MODEL = "deepseek/deepseek-flash"
phase = sys.argv[1]
TRIGGER = tuple((sys.argv[2] if len(sys.argv) > 2 else "agent_message_chunk,agent_thought_chunk,tool_call,plan").split(","))
RESUME_SID = sys.argv[3] if len(sys.argv) > 3 else None
log = open(os.path.join(HERE, f"probe-{phase}.jsonl"), "w", encoding="utf-8")
t0 = time.time()


def note(kind, **kw):
    rec = {"t": round(time.time() - t0, 3), "kind": kind, **kw}
    log.write(json.dumps(rec) + "\n")
    log.flush()
    print(json.dumps(rec)[:600], flush=True)


env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
job = OwnedJob()
proc = job.spawn([KILO, "acp"], cwd=REPO, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                 stderr=subprocess.DEVNULL)
note("spawned", pid=proc.pid, accounting=job.accounting())
inbox = queue.Queue()


def reader():
    for raw in proc.stdout:
        try:
            inbox.put(json.loads(raw.decode("utf-8", "replace")))
        except ValueError:
            note("non_json", line=raw[:200].decode("utf-8", "replace"))
    inbox.put({"_eof": True})


threading.Thread(target=reader, daemon=True).start()
nid = [0]


def write(msg):
    proc.stdin.write((json.dumps(msg) + "\n").encode())
    proc.stdin.flush()


def send(method, params, notify=False):
    msg = {"jsonrpc": "2.0", "method": method, "params": params}
    if not notify:
        nid[0] += 1
        msg["id"] = nid[0]
    write(msg)
    note("sent", method=method, id=msg.get("id"))
    return msg.get("id")


updates = {"count": 0, "first_at": None, "kinds": {}}


def wait_for(rid, timeout, on_update=None):
    end = time.time() + timeout
    while time.time() < end:
        try:
            m = inbox.get(timeout=0.5)
        except queue.Empty:
            continue
        if m.get("_eof"):
            note("eof")
            return None
        if m.get("id") == rid and ("result" in m or "error" in m):
            return m
        if m.get("method") == "session/update":
            u = (m.get("params") or {}).get("update") or {}
            k = u.get("sessionUpdate", "?")
            updates["kinds"][k] = updates["kinds"].get(k, 0) + 1
            updates["count"] += 1
            if updates["first_at"] is None:
                updates["first_at"] = round(time.time() - t0, 3)
            if k == "agent_message_chunk":
                c = (u.get("content") or {}).get("text")
                if c:
                    updates.setdefault("text", "")
                    updates["text"] = (updates["text"] + c)[:400]
            if on_update:
                on_update(k)
        elif m.get("method") == "session/request_permission":
            note("permission_request", id=m.get("id"))
            write({"jsonrpc": "2.0", "id": m["id"], "result": {"outcome": {"outcome": "cancelled"}}})
        elif "method" in m:
            note("agent_request_or_notice", method=m.get("method"), id=m.get("id"))
            if "id" in m:
                write({"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32601, "message": "not supported by probe"}})
    return "timeout"


def model_opt(options):
    return next((o for o in options if o.get("category") == "model" or o.get("id") == "model"), None)


r = wait_for(send("initialize", {"protocolVersion": 1, "clientCapabilities": {
    "fs": {"readTextFile": False, "writeTextFile": False}, "terminal": False}}), 60)
res = r.get("result") if isinstance(r, dict) else None
note("initialize", ok=bool(res), protocolVersion=(res or {}).get("protocolVersion"), agentInfo=(res or {}).get("agentInfo"),
     capabilities=(res or {}).get("agentCapabilities"), error=r.get("error") if isinstance(r, dict) else r)
r = wait_for(send("session/new", {"cwd": REPO, "mcpServers": []}), 60)
sn = r.get("result") if isinstance(r, dict) else None
sid = (sn or {}).get("sessionId")
models = (sn or {}).get("models") or {}
opts = (sn or {}).get("configOptions") or []
note("session_new", sessionId=sid, currentModel=models.get("currentModelId"),
     available_count=len(models.get("availableModels", [])),
     has_want=any(m.get("modelId") == WANT_MODEL for m in models.get("availableModels", [])),
     configOptions=[{"id": o.get("id"), "category": o.get("category"), "current": o.get("currentValue"),
                     "values": [v.get("value") for v in (o.get("options") or [])][:12]} for o in opts],
     modes=(sn or {}).get("modes"), error=r.get("error") if isinstance(r, dict) else r)

if phase == "resume" and RESUME_SID:
    r = wait_for(send("session/load", {"sessionId": RESUME_SID, "cwd": REPO, "mcpServers": []}), 90)
    note("session_load", ok=isinstance(r, dict) and "result" in r, replayed_updates=dict(updates),
         error=r.get("error") if isinstance(r, dict) else r)
    lres = (r.get("result") or {}) if isinstance(r, dict) else {}
    lopts = lres.get("configOptions") or []
    note("loaded_config", model=(model_opt(lopts) or {}).get("currentValue"),
         effort=next((o.get("currentValue") for o in lopts if o.get("id") == "effort"), None))
    if isinstance(r, dict) and "result" in r and (model_opt(lopts) or {}).get("currentValue") in (WANT_MODEL, None):
        updates.update({"count": 0, "first_at": None, "kinds": {}})
        r2 = wait_for(send("session/prompt", {"sessionId": RESUME_SID, "prompt": [{"type": "text",
                      "text": "In one short sentence: what did I ask you to do earlier in this session? Do not use tools."}]}), 120)
        note("resumed_prompt", stopReason=((r2 or {}).get("result") or {}).get("stopReason") if isinstance(r2, dict) else r2,
             updates=dict(updates))
if phase == "cancel" and sid:
    mo = model_opt(opts)
    cur = (mo or {}).get("currentValue") or models.get("currentModelId")
    if cur != WANT_MODEL:  # select the authorized direct route explicitly; never prompt on anything else
        if mo:
            r = wait_for(send("session/set_config_option", {"sessionId": sid, "configId": mo["id"], "value": WANT_MODEL}), 30)
            nopts = ((r or {}).get("result") or {}).get("configOptions") or [] if isinstance(r, dict) else []
            cur = (model_opt(nopts) or {}).get("currentValue")
        else:
            r = wait_for(send("session/set_model", {"sessionId": sid, "modelId": WANT_MODEL}), 30)
            cur = WANT_MODEL if isinstance(r, dict) and "result" in r else None
        note("set_model", response=r if not isinstance(r, dict) else {k: r[k] for k in r if k != "jsonrpc"})
    note("route_check", current_model=cur, authorized=cur == WANT_MODEL)
    eff = next((o for o in opts if o.get("id") == "effort"), None)
    eff_cur = (eff or {}).get("currentValue")
    if cur == WANT_MODEL and eff and eff_cur != "high":  # owner default for workers is High (REC section 2)
        r = wait_for(send("session/set_config_option", {"sessionId": sid, "configId": "effort", "value": "high"}), 30)
        nopts = ((r or {}).get("result") or {}).get("configOptions") or [] if isinstance(r, dict) else []
        eff_cur = next((o.get("currentValue") for o in nopts if o.get("id") == "effort"), None)
        note("set_effort", requested="high", reported_current=eff_cur, error=r.get("error") if isinstance(r, dict) else r)
    if cur == WANT_MODEL and eff_cur != "high":
        note("abort_effort_not_high", effort=eff_cur)
        cur = None
    if cur == WANT_MODEL:
        state = {"sent_at": None}

        def on_update(kind):
            if state["sent_at"] is None and kind in TRIGGER:
                state["sent_at"] = round(time.time() - t0, 3)
                send("session/cancel", {"sessionId": sid}, notify=True)

        prompt = ("Add a function convert_area(value, from_unit, to_unit) to a new file units/area.py supporting m2, km2, "
                  "ha, acre and ft2, with thorough docstrings, then write tests in tests/test_area.py and run them.")
        rid = send("session/prompt", {"sessionId": sid, "prompt": [{"type": "text", "text": prompt}]})
        r = wait_for(rid, 240, on_update)
        stop = ((r or {}).get("result") or {}).get("stopReason") if isinstance(r, dict) else None
        note("prompt_end", stopReason=stop, cancel_sent_at=state["sent_at"], ended_at=round(time.time() - t0, 3),
             updates=dict(updates), response=None if stop else r, job=job.accounting())
        updates.update({"count": 0, "first_at": None, "kinds": {}})
        r2 = wait_for(send("session/prompt", {"sessionId": sid, "prompt": [{"type": "text",
                      "text": "Reply with exactly the word OK and nothing else. Do not use tools."}]}), 120)
        note("followup", stopReason=((r2 or {}).get("result") or {}).get("stopReason") if isinstance(r2, dict) else r2,
             updates=dict(updates), job=job.accounting())

proc.stdin.close()
try:
    code = proc.wait(timeout=30)
    note("exited_by_itself", exit_code=code, job=job.accounting())
except subprocess.TimeoutExpired:
    note("did_not_exit_in_30s_fallback_job_terminate", job_before=job.accounting())
    job.terminate()
    note("job_terminated", exit_code=proc.wait(timeout=30), job=job.accounting())
job.close()
