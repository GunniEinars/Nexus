"""Local qualification of the NEXUS Mobile path (R1 gateway + R2 app build) against the REAL dcc-auto supervisor.
Loopback only. Remote access is enabled for the test and disabled again at the end."""
import http.client
import json
import os
import secrets
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "src", "command_center"))
import gateway as gw  # noqa: E402

PY = sys.executable
LAUNCHER = os.path.expanduser(r"~\.dcc\bin\dcc.py")
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "apps", "desktop", "dist-mobile")
PORT = 47123
results = []


def step(name, ok, detail=""):
    results.append((name, ok, detail))
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def dcc(*args):
    r = subprocess.run([PY, LAUNCHER, *args], capture_output=True, text=True)
    return r.returncode, r.stdout


LAST = {}


def req(method, path, body=None, dev=None, key=None):
    raw = json.dumps(body).encode() if body is not None else b""
    h = {"Host": f"127.0.0.1:{PORT}", "Content-Type": "application/json"}
    if dev:
        ts, nonce = int(time.time() * 1000), secrets.token_urlsafe(18)
        h.update({"X-Nexus-Device": dev, "X-Nexus-Timestamp": str(ts), "X-Nexus-Nonce": nonce,
                  "X-Nexus-Signature": gw.sign(gw._unb64(key), method, path, ts, nonce, raw)})
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=15)
    c.request(method, path, body=raw or None, headers=h)
    r = c.getresponse()
    data = r.read()
    c.close()
    ct = r.getheader("Content-Type") or ""
    LAST.update(status=r.status, raw=data, host=r.getheader("X-Nexus-Host"), sig=r.getheader("X-Nexus-Response-Signature"),
                nonce=h.get("X-Nexus-Nonce"))
    return r.status, (json.loads(data) if data and "json" in ct else data), r.getheader("Content-Security-Policy")


if os.path.exists(os.path.expanduser(os.path.join("~", ".dcc", "projects", "dcc-auto", "state", "PAUSE"))):
    sys.exit("dcc-auto is paused (by its principal or the owner); this probe pauses and resumes it, so it would override that pause. Run it when the project is not paused.")
serve = subprocess.Popen([PY, LAUNCHER, "remote", "serve", "--port", str(PORT), "--static", STATIC, "--max-seconds", "240"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
time.sleep(3)
try:
    code, _, _ = req("GET", "/r/v1/projects")
    step("disabled by default returns 503", code == 503, f"HTTP {code}")
    dcc("remote", "enable")
    code, body, csp = req("GET", "/app/")
    step("mobile app shell served with CSP", code == 200 and b"<" in body and "default-src 'self'" in (csp or ""), f"HTTP {code}")
    rc, out = dcc("remote", "pair", "--name", "Qualification device", "--project", "dcc-auto")
    pairing = json.loads(out)
    code, red, _ = req("POST", "/r/v1/pair", {"pairing_secret": pairing["pairing_secret"]})
    dev, key = red["device_id"], red["device_key"]
    rc, pend_out = dcc("remote", "pending")
    pend = {d["device_id"]: d["confirmation_code"] for d in json.loads(pend_out)}
    step("pairing redeemed; device pending; device-bound code (G6f) matches `dcc remote pending`",
         code == 200 and red["status"] == "pending" and "confirmation_code" not in pairing
         and pend.get(red["device_id"]) == red["confirmation_code"])
    code, _, _ = req("GET", "/r/v1/projects", dev=dev, key=key)
    step("pending device refused", code == 401, f"HTTP {code}")
    import hostkey
    hid, hk = red["host"]["host_id"], red["host_key"]
    step("host proof and ES256 host key verify (D59)", red["host_proof"] == gw.host_proof(pairing["pairing_secret"], hid, dev)
         and hostkey.verify(hk["public_raw"], hostkey.pairing_message(hid, dev, red["host_proof"], hk["key_id"]),
                            red["host_key_signature"]), f"{hid} {hk['key_id']}")
    wrong = "000000" if red["confirmation_code"] != "000000" else "111111"
    rc_wrong, _ = dcc("remote", "confirm", dev, wrong)
    step("wrong confirmation code refused (G6f)", rc_wrong != 0)
    rc, _ = dcc("remote", "confirm", dev, red["confirmation_code"])
    code, body, _ = req("GET", "/r/v1/projects", dev=dev, key=key)
    step("confirmed device sees only its project", code == 200 and [p["id"] for p in body["projects"]] == ["dcc-auto"])
    step("response signed by the paired host for this request (D59)", LAST["host"] == hid and LAST["sig"] ==
         gw.response_signature(gw._unb64(key), hid, LAST["nonce"], LAST["status"], LAST["raw"]))
    code, hb, _ = req("GET", "/r/v1/host", dev=dev, key=key)
    step("host proves the pinned key for a fresh nonce (D59)", code == 200 and hb["host_key"]["key_id"] == hk["key_id"]
         and hostkey.verify(hk["public_raw"], "\n".join(["nexus-host-key-check/1", hid, LAST["nonce"]]).encode(), hb["key_check"]))
    code, snap, _ = req("GET", "/r/v1/projects/dcc-auto/snapshot", dev=dev, key=key)
    step("snapshot via gateway", code == 200 and snap["project_id"] == "dcc-auto", f"{len(snap.get('tasks', []))} tasks")
    code, ex, _ = req("GET", "/r/v1/projects/dcc-auto/execution", dev=dev, key=key)
    step("execution defaults visible remotely (Model default)", code == 200 and ex["roles"]["principal"]["reasoning_effort"]["current"] is None)
    cid = f"{dev}-pause-{int(time.time())}"
    code, rcpt, _ = req("POST", "/r/v1/projects/dcc-auto/commands", {"command_id": cid, "kind": "pause"}, dev=dev, key=key)
    step("emergency-tier pause accepted (no extra friction)", code == 202 and rcpt["state"] == "accepted", f"HTTP {code}")
    state = None
    for _ in range(60):
        code, cmds, _ = req("GET", "/r/v1/projects/dcc-auto/commands", dev=dev, key=key)
        mine = next((c for c in cmds["commands"] if c["command_id"] == cid), None)
        state = mine and mine["state"]
        if state in ("succeeded", "failed", "rejected"):
            break
        time.sleep(2)
    paused = os.path.exists(os.path.expanduser(r"~\.dcc\projects\dcc-auto\state\PAUSE"))
    step("real supervisor executed the device's pause", state == "succeeded" and paused and mine["issued_by"] == f"device:{dev}",
         f"state={state} issued_by={mine and mine['issued_by']} PAUSE file={paused}")
    rid = f"{dev}-resume-{int(time.time())}"
    code, _, _ = req("POST", "/r/v1/projects/dcc-auto/commands", {"command_id": rid, "kind": "resume"}, dev=dev, key=key)
    step("standard-tier resume without confirmation refused", code == 428, f"HTTP {code}")
    code, _, _ = req("POST", "/r/v1/projects/dcc-auto/commands", {"command_id": rid, "kind": "resume", "confirmed": True}, dev=dev, key=key)
    for _ in range(60):
        _, cmds, _ = req("GET", "/r/v1/projects/dcc-auto/commands", dev=dev, key=key)
        mine = next((c for c in cmds["commands"] if c["command_id"] == rid), None)
        if mine and mine["state"] in ("succeeded", "failed", "rejected"):
            break
        time.sleep(2)
    paused = os.path.exists(os.path.expanduser(r"~\.dcc\projects\dcc-auto\state\PAUSE"))
    step("confirmed resume executed by the supervisor", code == 202 and mine["state"] == "succeeded" and not paused,
         f"state={mine and mine['state']} PAUSE file={paused}")
    code, _, _ = req("POST", "/r/v1/projects/dcc-auto/commands", {"command_id": f"{dev}-nps-1", "kind": "new_principal_session",
                                                                  "confirmed": True}, dev=dev, key=key)
    step("restricted command refused remotely", code == 403, f"HTTP {code}")
    dcc("remote", "revoke", dev)
    code, _, _ = req("GET", "/r/v1/projects", dev=dev, key=key)
    step("revoked device refused", code == 401, f"HTTP {code}")
finally:
    dcc("remote", "disable")
    code, _, _ = req("GET", "/r/v1/projects")
    step("remote access disabled again", code == 503, f"HTTP {code}")
    serve.wait(timeout=300)
print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")
