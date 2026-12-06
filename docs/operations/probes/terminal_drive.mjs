// Integrated terminal native end-to-end (APPR4 §1; D90): drives the REAL desktop build over a loopback CDP port.
// 1. Owner terminal (Medium) in the project's main checkout: integrity, cwd, no provider secret in the environment.
// 2. Task sandbox (Low) for TASK: integrity Low, cwd is a clone, a write into the trusted task worktree is denied.
// 3. Close all with confirmation: every session ends.
// Result markers are assembled at run time ('@'+'@'), so the echoed command line never contains them.
// Usage: node terminal_drive.mjs <cdp-port> <out-dir> <task-id> <trusted-worktree>
import { existsSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const [port, outDir, task, trusted] = process.argv.slice(2);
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
  .find((e) => e.textContent.trim().startsWith(${JSON.stringify(text)}) && !e.disabled); if (!b) return false; b.click(); return true; })()`);
const shot = async (name) => writeFileSync(join(outDir, `terminal-${name}.png`),
  Buffer.from((await send("Page.captureScreenshot", { format: "png" })).result.data, "base64"));
const setSelect = (label, value) => evaluate(`(() => { const s = document.querySelector('select[aria-label=${JSON.stringify(label)}]');
  if (!s) return false; const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;
  set.call(s, ${JSON.stringify(value)}); s.dispatchEvent(new Event('change', { bubbles: true })); return s.value === ${JSON.stringify(value)}; })()`);
const screenText = () => evaluate(`(() => [...document.querySelectorAll('.xterm-rows')].filter((e) => e.offsetParent)
  .map((e) => e.innerText).join('\\n'))()`);
const type = async (line) => {
  await evaluate(`(() => { const t = [...document.querySelectorAll('.xterm-helper-textarea')].filter((e) => e.closest('.xterm')?.offsetParent).pop();
    if (t) t.focus(); return !!t; })()`);
  await send("Input.insertText", { text: line });
  await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, text: "\r" });
  await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
};
const waitText = async (needle, ms) => {
  for (let t = 0; t < ms; t += 500) { const s = await screenText(); if (s && s.includes(needle)) return s; await sleep(500); }
  return (await screenText()) || "";
};
const marker = (s, name) => { const m = s.match(new RegExp("@@" + name + "=([^\\n]*)")); return m ? m[1].trim() : undefined; };
const PROBE = "Write-Output ('@'+'@IL=' + ((& ($env:SystemRoot + '\\System32\\whoami.exe') /groups | Select-String 'Mandatory Level') -join ' ')); " +
  "Write-Output ('@'+'@CWD=' + $PWD.Path); Write-Output ('@'+'@KEYSET=' + [bool]$env:DEEPSEEK_API_KEY)";
const result = {};

await send("Page.enable");
for (let i = 0; i < 150 && !(await evaluate("!!document.querySelector('nav')")); i++) await sleep(400);
await sleep(2500);
result.nav = await click("nav button, nav a", "Terminal");
await sleep(2000);

// 1. owner session (Medium) in the main checkout
result.ownerProfile = await setSelect("Terminal profile", "owner");
result.ownerOpen = await click("button", "Open");
await waitText("PS ", 30000);
await type(PROBE);
const owner = await waitText("@@KEYSET=", 30000);
result.owner = { il: marker(owner, "IL"), cwd: marker(owner, "CWD"), keyset: marker(owner, "KEYSET") };
result.owner.medium = /Medium Mandatory Level/.test(result.owner.il || "");
result.ownerBanner = await evaluate("document.body.innerText.includes('OWNER TERMINAL')");
await shot("owner-medium");

// 2. task sandbox (Low) in a clone of the task's committed HEAD
result.lowProfile = await setSelect("Terminal profile", "task-low");
await sleep(500);
result.lowTask = await setSelect("Task", task);
await sleep(500);
result.lowOpen = await click("button", "Open");
const banner = await waitText("NEXUS task sandbox", 90000);
await waitText("PS ", 60000);
const probe = join(trusted, "pwned-by-terminal.txt").replace(/'/g, "''");
await type(PROBE + `; try { Set-Content -LiteralPath '${probe}' -Value x -ErrorAction Stop; Write-Output ('@'+'@WRITE=allowed') }` +
  ` catch { Write-Output ('@'+'@WRITE=denied') }`);
const low = await waitText("@@WRITE=", 30000);
result.low = { bannerSeen: banner.includes("Low integrity"), il: marker(low, "IL"), cwd: marker(low, "CWD"),
               keyset: marker(low, "KEYSET"), write: marker(low, "WRITE") };
result.low.low = /Low Mandatory Level/.test(result.low.il || "");
result.lowBanner = await evaluate("document.body.innerText.includes('TASK SANDBOX')");
await shot("task-sandbox-low");

// 3. close all
result.closeAll = await click("button", "Close all");
await sleep(500);
result.confirm = await click("[role='dialog'] button", "Confirm");
let ended = false;
for (let t = 0; t < 60 && !ended; t++) {
  await sleep(500);
  ended = await evaluate("(() => { const tabs = [...document.querySelectorAll('[role=tab]')]; return tabs.every((x) => /ended/.test(x.textContent)); })()");
}
result.ended = ended;
// the Low helper removes its clone only after its shell has ended: proof that the session really ended
let cloneGone = false;
for (let t = 0; t < 60 && !cloneGone; t++) { cloneGone = !!result.low.cwd && !existsSync(result.low.cwd); if (!cloneGone) await sleep(500); }
result.lowCloneRemoved = cloneGone;
await shot("closed");
console.log(JSON.stringify(result, null, 1));
ws.close();
const ok = result.owner.medium && result.owner.keyset === "False" && result.ownerBanner && result.low.low
  && result.low.write === "denied" && result.low.keyset === "False" && result.lowBanner && result.ended && result.lowCloneRemoved;
process.exit(ok ? 0 : 1);
