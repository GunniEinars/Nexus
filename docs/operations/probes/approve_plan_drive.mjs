// Plan-mode end-to-end, owner step (D66): in the REAL desktop build open the Principal workspace, find the
// principal's answer to the plan turn, click "Approve plan" (sends approve plan:<id> + the execution mission),
// verify the app reports the approval as accepted. Screenshots before/after. Usage: node approve_plan_drive.mjs <port> <dir>
import { writeFileSync } from "node:fs";
import { join } from "node:path";

const [port, outDir] = process.argv.slice(2);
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

await send("Page.enable");
await until("!!document.querySelector('nav')", 60000);
await sleep(2500);
await evaluate(`[...document.querySelectorAll("nav button, nav a")].find((e) => e.textContent.trim().startsWith("Principal"))?.click()`);
const btn = await until(`(() => { const b = [...document.querySelectorAll("button")].find((e) => e.textContent.trim() === "Approve plan");
  if (!b) return false; b.scrollIntoView({ block: "center" }); return true; })()`, 30000);
step("the principal's plan answer offers Approve plan", btn);
await sleep(800);
await shot("nexus-plan-e2e-1-before-approval.png");
await evaluate(`[...document.querySelectorAll("button")].find((e) => e.textContent.trim() === "Approve plan")?.click()`);
const sent = await until("document.body.textContent.includes('Approval sent')", 20000);
step("approval sent from the app (accepted, not yet executed)", sent);
await sleep(4000);
await shot("nexus-plan-e2e-2-after-approval.png");
writeFileSync(join(outDir, "approve-results.json"), JSON.stringify(results, null, 2));
ws.close();
process.exit(results.every((r) => r.ok) ? 0 : 1);
