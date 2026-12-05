// Native visual check of G4 (D60) in the REAL desktop build: Principal workspace Chat / Plan / Goal modes, goal form,
// Goals panel. Sends nothing (no principal activation). Node >= 22 built-ins only.
// Usage: node g4_ui_drive.mjs <cdp-port> <screenshot-dir>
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
const clickText = (sel, text) => evaluate(`(() => { const b = [...document.querySelectorAll(${JSON.stringify(sel)})]
  .find((e) => e.textContent.trim().startsWith(${JSON.stringify(text)})); if (!b || b.disabled) return false;
  b.scrollIntoView({ block: "center" }); b.click(); return true; })()`);
const shot = async (name) => writeFileSync(join(outDir, name), Buffer.from((await send("Page.captureScreenshot", { format: "png" })).result.data, "base64"));

await send("Page.enable");
await until("document.querySelector('nav') !== null", 60000);
await sleep(1500);
step("open Principal workspace", await clickText("nav button, nav a", "Principal"));
step("mode switcher shows Chat / Plan / Goal", await until(`(() => { const g = document.querySelector('[aria-label="Send as"]');
  return g && ["Chat", "Plan", "Goal"].every((m) => g.textContent.includes(m)); })()`));
await shot("g4-1-chat.png");
step("Plan mode explains plan-only", (await clickText("[aria-label='Send as'] button", "Plan"))
  && await until("document.body.textContent.includes('does not start work until you approve')"));
await shot("g4-2-plan.png");
step("Goal mode shows the goal form", (await clickText("[aria-label='Send as'] button", "Goal"))
  && await until("!!document.querySelector('#gf-title')"));
await shot("g4-3-goal-form.png");
const opened = await evaluate(`(() => { const p = document.querySelector('[aria-label="Goals panel"]'); if (!p) return 'no panel';
  const b = p.querySelector('button'); if (b && b.getAttribute('aria-expanded') === 'false') b.click(); return 'ok'; })()`);
step("Goals panel present", opened === "ok", opened);
await sleep(2500);
const panelText = await evaluate("document.querySelector('[aria-label=\"Goals panel\"]')?.textContent.slice(0, 200) ?? ''");
step("Goals panel loads from the real API (no error)", panelText && !/HTTP 4|HTTP 5|failed/i.test(panelText), panelText.slice(0, 120));
await shot("g4-4-goals-panel.png");
writeFileSync(join(outDir, "g4-results.json"), JSON.stringify(results, null, 2));
ws.close();
process.exit(results.every((r) => r.ok) ? 0 : 1);
