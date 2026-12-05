// Visual checkpoint gallery (LAI §13): native screenshots of every main NEXUS desktop section in the REAL build.
// Read-only: switches views and Principal modes, submits nothing. Usage: node gallery_drive.mjs <cdp-port> <dir> [tag]
import { writeFileSync } from "node:fs";
import { join } from "node:path";

const [port, outDir, tag = "state"] = process.argv.slice(2);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === "page");
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
let id = 0;
const pending = new Map();
ws.onmessage = (m) => { const msg = JSON.parse(m.data); if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); } };
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const evaluate = async (expr) => (await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result?.result?.value;
const click = (sel, text) => evaluate(`(() => { const b = [...document.querySelectorAll(${JSON.stringify(sel)})]
  .find((e) => e.textContent.trim().startsWith(${JSON.stringify(text)})); if (!b) return false; b.click(); return true; })()`);
const shot = async (name) => writeFileSync(join(outDir, `nexus-${tag}-${name}.png`),
  Buffer.from((await send("Page.captureScreenshot", { format: "png" })).result.data, "base64"));
const done = [];

await send("Page.enable");
for (let i = 0; i < 150 && !(await evaluate("!!document.querySelector('nav')")); i++) await sleep(400);
await sleep(2500);
for (const [label, name] of [["Mission Control", "mission-control"], ["Team", "team"], ["Activity", "activity"],
                             ["Plan", "plan"], ["Runs & review", "runs"], ["Visual feedback", "visual-feedback"],
                             ["Quality", "quality"], ["Projects", "projects"], ["Connections", "connections"],
                             ["Team Builder", "team-builder"], ["Settings", "settings"]]) {
  if (await click("nav button, nav a", label)) { await sleep(2500); await shot(name); done.push(name); }
}
if (await click("nav button, nav a", "Principal")) {
  await sleep(2500);
  for (const mode of ["Chat", "Plan", "Goal"]) {
    if (await click("[aria-label='Send as'] button", mode)) { await sleep(1200); await shot(`principal-${mode.toLowerCase()}`); done.push(`principal-${mode}`); }
  }
}
console.log(JSON.stringify({ shots: done }));
ws.close();
process.exit(done.length >= 12 ? 0 : 1);
