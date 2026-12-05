// API recovery qualification (LQC priority 4) in the REAL desktop build: stop the local API through its own STOP
// file (`dcc api stop`), verify the app shows the offline card, recover with the app's "Start local API" button
// (launcher, promoted runtime), verify projects load again and the live stream reconnects. Screenshots of both states.
// Usage: node api_recovery_drive.mjs <cdp-port> <out-dir>
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";

const [port, outDir] = process.argv.slice(2);
const PY = join(homedir(), "AppData", "Local", "Microsoft", "WindowsApps", "python.exe");
const LAUNCHER = join(homedir(), ".dcc", "bin", "dcc.py");
const results = [];
const step = (name, ok, detail = "") => { results.push({ name, ok: !!ok, detail }); console.log(`${ok ? "PASS" : "FAIL"} ${name}${detail ? " — " + detail : ""}`); return ok; };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === "page");
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
let id = 0;
const pending = new Map();
ws.onmessage = (m) => { const msg = JSON.parse(m.data); if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); } };
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const evaluate = async (expr) => (await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result?.result?.value;
const until = async (expr, ms) => { const end = Date.now() + ms; while (Date.now() < end) { const v = await evaluate(expr); if (v) return v; await sleep(500); } return null; };
const shot = async (name) => writeFileSync(join(outDir, name), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).result.data, "base64"));
const OFFLINE = "document.body.textContent.includes('The NEXUS local API is not reachable')";

await send("Page.enable");
await until("!!document.querySelector('nav')", 60000);
await sleep(3000);
step("app connected to the API (no offline card)", !(await evaluate(OFFLINE)));
const t0 = Date.now();
execFileSync(PY, [LAUNCHER, "api", "stop"], { stdio: "ignore" });
const offline = await until(OFFLINE, 30000);
step("API stopped: the app shows the offline card", offline, `${Math.round((Date.now() - t0) / 1000)} s after stop`);
await shot("nexus-api-recovery-1-offline.png");
const t1 = Date.now();
const clicked = await evaluate(`(() => { const b = [...document.querySelectorAll("button")].find((e) => e.textContent.trim() === "Start local API");
  if (!b) return false; b.click(); return true; })()`);
step("owner recovers with the app's Start local API button", clicked);
const back = await until(`!(${OFFLINE}) && document.querySelectorAll('nav button').length > 3`, 60000);
step("API restarted by the launcher; projects load again", back, `${Math.round((Date.now() - t1) / 1000)} s after click`);
await sleep(6000);
const live = await evaluate("document.body.textContent.match(/(Live|live|Idle|Developing|Principal working)/)?.[0] ?? ''");
step("live status shown again after recovery", live, live);
await shot("nexus-api-recovery-2-recovered.png");
writeFileSync(join(outDir, "api-recovery-results.json"), JSON.stringify(results, null, 2));
ws.close();
process.exit(results.every((r) => r.ok) ? 0 : 1);
