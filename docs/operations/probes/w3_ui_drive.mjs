// Native end-to-end of the W3 Visual feedback UI (D58) through the REAL desktop build, driven over the WebView2
// DevTools port on loopback (launched by native.py --cdp). Node >= 22 built-ins only (fetch, WebSocket).
// Usage: node w3_ui_drive.mjs <cdp-port> <screenshot-dir>
// Steps: open "Visual feedback" -> "Capture running build" -> wait for the capture in the gallery -> open it ->
// draw a box with real pointer input -> note -> send to the principal -> wait for the outcome -> screenshots.
import { writeFileSync } from "node:fs";
import { join } from "node:path";

const [port, outDir] = process.argv.slice(2);
const results = [];
const step = (name, ok, detail = "") => {
  results.push({ name, ok: !!ok, detail });
  console.log(`${ok ? "PASS" : "FAIL"} ${name}${detail ? " — " + detail : ""}`);
  return ok;
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const page = targets.find((t) => t.type === "page");
if (!page) throw new Error("no page target");
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
let id = 0;
const pending = new Map();
ws.onmessage = (m) => {
  const msg = JSON.parse(m.data);
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
};
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const evaluate = async (expr) => {
  const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 400));
  return r.result?.result?.value;
};
const until = async (expr, timeoutMs = 30000) => {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    const v = await evaluate(expr);
    if (v) return v;
    await sleep(500);
  }
  return null;
};
const clickText = (sel, text) => evaluate(`(() => { const b = [...document.querySelectorAll(${JSON.stringify(sel)})]
  .find((e) => e.textContent.trim().startsWith(${JSON.stringify(text)})); if (!b || b.disabled) return false;
  b.scrollIntoView({ block: "center" }); b.click(); return true; })()`);
const shot = async (name) => {
  const r = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(join(outDir, name), Buffer.from(r.result.data, "base64"));
};

await send("Page.enable");
await send("Runtime.enable");
await until("document.querySelector('nav') !== null", 60000);
await sleep(1500);
step("navigate to Visual feedback", await clickText("nav button, nav a", "Visual feedback"));
if (!step("Visual view rendered", await until("!!document.querySelector('section[aria-label=\"Capture running build\"]')"))) {
  await shot("w3-e2e-debug.png");
  console.log("DEBUG", await evaluate("JSON.stringify({h: [...document.querySelectorAll('h1,h2')].map(e=>e.textContent).slice(0,8), main: document.querySelector('main')?.textContent.slice(0,400)})"));
  process.exit(1);
}
const before = await evaluate("document.querySelectorAll('.vv-card').length");
await evaluate(`(() => { const i = document.querySelector('input[aria-label="Label (optional)"]');
  const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
  set.call(i, 'W3 native end-to-end'); i.dispatchEvent(new Event('input', { bubbles: true })); return true; })()`);
step("capture requested from the UI", await clickText("section[aria-label='Capture running build'] button", "Capture running build"));
const after = await until(`document.querySelectorAll('.vv-card').length > ${before} ? document.querySelectorAll('.vv-card').length : 0`, 60000);
step("the supervisor's capture appears in the gallery", after, `cards ${before} -> ${after}`);
const err = await evaluate("document.querySelector('section[aria-label=\"Capture running build\"] [role=alert]')?.textContent ?? ''");
if (err) step("capture error shown", false, err);
await evaluate("document.querySelector('.vv-card')?.closest('button,a,[role=button]')?.click() ?? document.querySelector('.vv-card')?.click(); true");
step("capture detail opened", await until("!!document.querySelector('[data-testid=\"ac-overlay\"]')", 20000));
await until("(() => { const i = document.querySelector('.ac-image'); return i && i.complete && i.naturalWidth > 0; })()", 20000);
await shot("w3-e2e-1-capture-detail.png");
await clickText(".vv-toolbar button", "Box");
await evaluate(`document.querySelector('[data-testid="ac-overlay"]').scrollIntoView({ block: "center" })`);
await sleep(600);
const box = await evaluate(`(() => { const r = document.querySelector('[data-testid="ac-overlay"]').getBoundingClientRect();
  return { x: r.left, y: r.top, w: r.width, h: r.height }; })()`);
const px = (fx, fy) => ({ x: box.x + box.w * fx, y: box.y + box.h * fy });
const a = px(0.05, 0.05), b = px(0.35, 0.2);
await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: a.x, y: a.y });
await send("Input.dispatchMouseEvent", { type: "mousePressed", x: a.x, y: a.y, button: "left", buttons: 1, clickCount: 1 });
for (let i = 1; i <= 8; i++) {
  const p = { x: a.x + (b.x - a.x) * i / 8, y: a.y + (b.y - a.y) * i / 8 };
  await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: p.x, y: p.y, button: "left", buttons: 1 });
  await sleep(30);
}
await send("Input.dispatchMouseEvent", { type: "mouseReleased", x: b.x, y: b.y, button: "left", buttons: 0, clickCount: 1 });
const n = await until("document.querySelectorAll('.ac-list [role=listitem]').length", 5000);
step("box drawn with real pointer input", n >= 1, `${n} annotation(s)`);
await evaluate(`(() => { const t = document.querySelector('[aria-label^="Text for annotation"]'); if (!t) return false;
  const proto = t.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(t, 'Brand area (qualification)');
  t.dispatchEvent(new Event('input', { bubbles: true })); return true; })()`);
await evaluate(`(() => { const t = document.querySelector('textarea[aria-label="Owner note (optional)"]');
  Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(t,
    'W3 native end-to-end qualification. No action needed: reply with one line confirming you can open the annotated image.');
  t.dispatchEvent(new Event('input', { bubbles: true })); return true; })()`);
await shot("w3-e2e-2-annotated.png");
step("feedback sent from the UI", await clickText(".vv-detail button", "Send to the principal"));
const sent = await until("document.body.textContent.includes('Sent — accepted by NEXUS') ? 'yes' : ''", 20000);
step("UI reports accepted (not done)", sent);
const past = await until("document.querySelectorAll('section[aria-label=\"Past feedback\"] li').length", 60000);
step("supervisor executed it: past feedback lists the annotated image", past, `${past} item(s)`);
await sleep(2000);
await shot("w3-e2e-3-past-feedback.png");
writeFileSync(join(outDir, "w3-e2e-results.json"), JSON.stringify(results, null, 2));
ws.close();
process.exit(results.every((r) => r.ok) ? 0 : 1);
