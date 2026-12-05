// Drives the headless Edge "phone" for mobile_gallery.py: waits for pairing to complete (the workstation confirms),
// then screenshots Projects, project home, conversation, controls and goals. Read-only (no commands sent).
// Usage: node mobile_gallery_drive.mjs <cdp-port> <out-dir> <project> <gateway-port>
import { writeFileSync } from "node:fs";
import { join } from "node:path";

const [port, outDir, project, gw] = process.argv.slice(2);
if (!gw) process.exit(0);  // warm-up call
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === "page");
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
let id = 0;
const pending = new Map();
ws.onmessage = (m) => { const msg = JSON.parse(m.data); if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); } };
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const evaluate = async (expr) => (await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result?.result?.value;
const shot = async (name) => writeFileSync(join(outDir, `nexus-mobile-${name}.png`),
  Buffer.from((await send("Page.captureScreenshot", { format: "png" })).result.data, "base64"));
const go = async (path) => { await send("Page.navigate", { url: `http://127.0.0.1:${gw}${path}` }); await sleep(3500); };
await send("Page.enable");
await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
await sleep(2000);
await shot("pairing");
// the owner taps Pair (the secret is prefilled from the link fragment)
for (let i = 0; i < 30; i++) {
  const ok = await evaluate(`(() => { const b = [...document.querySelectorAll("button")].find((e) => e.textContent.trim() === "Pair");
    if (!b || b.disabled) return false; b.click(); return true; })()`);
  if (ok) break;
  await sleep(500);
}
await sleep(2500);
await shot("pairing-code");
// the app polls checkConfirmed every 3 s after the workstation confirms
for (let i = 0; i < 40 && (await evaluate("location.pathname")) === "/app/pair"; i++) await sleep(1000);
await sleep(2000);
const shots = [];
for (const [path, name] of [["/app", "projects"], [`/app/p/${project}`, "project-home"], [`/app/p/${project}/chat`, "conversation"],
                            [`/app/p/${project}/controls`, "controls"], [`/app/p/${project}/goals`, "goals"]]) {
  await go(path);
  await shot(name);
  shots.push(name);
}
const body = await evaluate("document.body.innerText.slice(0, 300)");
console.log(JSON.stringify({ shots, last_page_text: body }));
ws.close();
