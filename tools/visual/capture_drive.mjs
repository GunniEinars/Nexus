// Minimal CDP screenshot driver for the WS3 visual-regression probe (docs/operations/probes/visual_regression.py).
// Node >= 22 built-ins only (fetch, WebSocket). Usage:
//   node capture_drive.mjs <cdp-port> <out-file> <url> <width> <height> <mobile:0|1>
// Sets an emulated viewport, navigates, waits for the app to settle, then writes one PNG.
import { writeFileSync } from "node:fs";

const [port, outFile, url, width, height, mobile] = process.argv.slice(2);
if (!port || !outFile || !url) process.exit(2);
const w = Number(width) || 1280;
const h = Number(height) || 800;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const page = targets.find((t) => t.type === "page");
if (!page) throw new Error("no page target");
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
let id = 0;
const pending = new Map();
ws.onmessage = (m) => {
  const msg = JSON.parse(m.data);
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
};
const send = (method, params = {}) => new Promise((resolve) => {
  const i = ++id;
  pending.set(i, resolve);
  ws.send(JSON.stringify({ id: i, method, params }));
});

await send("Page.enable");
await send("Runtime.enable");
await send("Emulation.setDeviceMetricsOverride", {
  width: w, height: h, deviceScaleFactor: 1, mobile: mobile === "1",
});
await send("Page.navigate", { url });
// Wait for the document and one settle interval so fonts and the first render are done.
for (let i = 0; i < 120; i++) {
  const ready = await send("Runtime.evaluate", { expression: "document.readyState", returnByValue: true });
  if (ready.result?.result?.value === "complete") break;
  await sleep(250);
}
await sleep(2000);
const shot = await send("Page.captureScreenshot", { format: "png" });
if (shot.error || !shot.result?.data) throw new Error(JSON.stringify(shot.error ?? "no screenshot data"));
writeFileSync(outFile, Buffer.from(shot.result.data, "base64"));
console.log(JSON.stringify({ out: outFile, width: w, height: h, url }));
ws.close();
process.exit(0);
