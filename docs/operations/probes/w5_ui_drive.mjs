// Native read-only check of W5 + D64 in the REAL desktop build: Connections (this computer, harnesses, runtimes,
// discovered local models with qualification) and Team Builder (models, effort, capacity, local-model suggestions).
// Submits nothing. Usage: node w5_ui_drive.mjs <cdp-port> <screenshot-dir>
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
const until = async (expr, ms = 20000) => { const end = Date.now() + ms; while (Date.now() < end) { const v = await evaluate(expr); if (v) return v; await sleep(400); } return null; };
const clickNav = (text) => evaluate(`(() => { const b = [...document.querySelectorAll("nav button, nav a")]
  .find((e) => e.textContent.trim().startsWith(${JSON.stringify(text)})); if (!b) return false; b.click(); return true; })()`);
const shot = async (name) => writeFileSync(join(outDir, name), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).result.data, "base64"));
const region = (name, expr) => `(() => { const r = document.querySelector('[aria-label=${JSON.stringify(name)}]'); return r ? (${expr}) : null; })()`;

await send("Page.enable");
await until("document.querySelector('nav') !== null", 60000);
await sleep(1500);
step("open Connections", await clickNav("Connections"));
step("harnesses listed (Claude Code, Kilo)", await until(region("Harnesses", "/Claude/.test(r.textContent) && /Kilo/i.test(r.textContent)")));
const lm = await until(region("Local models", "r.textContent"));
step("discovered local models shown (no hardcoded list)", lm && /inkling-2-mini/.test(lm) && /qwen3/.test(lm), (lm || "").slice(0, 160));
step("qualification states shown (Qwen not qualified)", lm && /not qualified/.test(lm));
await evaluate(`document.querySelector('[aria-label="Local models"]')?.scrollIntoView({ block: "start" })`);
await sleep(500);
await shot("w5-1-connections-local-models.png");
step("open Team Builder", await clickNav("Team Builder"));
step("principal and worker model fields loaded", await until("!!document.querySelector('[aria-label=\"Principal model\"]') && !!document.querySelector('[aria-label=\"Worker model\"]')"));
const opts = await until("document.querySelectorAll('#tb-local-models option').length");
step("worker field suggests the discovered local models", opts >= 2, `${opts} suggestions`);
const defaults = await evaluate("document.body.textContent.includes('Opus') || document.body.textContent.includes('opus')");
step("owner-approved defaults visible", defaults);
await shot("w5-2-team-builder.png");
writeFileSync(join(outDir, "w5-results.json"), JSON.stringify(results, null, 2));
ws.close();
process.exit(results.every((r) => r.ok) ? 0 : 1);
