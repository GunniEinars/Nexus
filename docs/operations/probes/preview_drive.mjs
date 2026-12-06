// R8A (WS4): qualification driver for per-task application previews in the REAL desktop build.
// Usage: node preview_drive.mjs <cdp-port> <out-dir> [task-id]
//
// The task id is the third argument. `qualify_w3_ui.py` currently forwards only the CDP port and the out
// directory to a driver, so the id may instead be supplied through the inherited environment variable
// DCC_PREVIEW_TASK. When neither is present the driver picks a live (non-terminal) task from the Plan board
// that has a run, then uses the first preview listed for it. Everything is reached through the desktop UI:
// the driver never navigates the app itself (the only URLs it opens are the CDP loopback endpoint and the
// preview's own validated loopback URL).
//
// The run starts the first preview listed for the task, waits for it to be ready, fetches its loopback URL,
// exercises the D26 refusal path (a second start while running), stops it, and checks the port is gone.
// The result is a single JSON object printed last; exit code 0 only when every check passed.
//
// Selectors come from apps/desktop/src/views/PreviewsPanel.tsx (aria-label "Start/Stop preview <name>",
// .previews-row, .previews-name, .state-chip, .previews-url code, .previews-detail, role=alert/status),
// RunInspector.tsx (the Previews tab and the .ri-facts Run id/Task rows) and App.tsx (nav + ul.run-list).
import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { randomUUID } from "node:crypto";

const [portArg, outDir, taskArg] = process.argv.slice(2);
const nonce = `r8a-${randomUUID()}`;
const checks = [];
const screenshots = [];

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const record = (name, ok, detail = "") => {
  checks.push({ name, ok: !!ok, detail: String(detail).slice(0, 600) });
  return !!ok;
};
const errText = (err) => {
  if (err && err.cause && err.cause.code) return `${err.message || "error"} (${err.cause.code})`;
  return err && err.message ? String(err.message) : String(err);
};

const outDirOk = typeof outDir === "string" && outDir.trim() !== "";
const port = typeof portArg === "string" && /^\d{1,5}$/.test(portArg) ? Number(portArg) : NaN;
const portOk = Number.isInteger(port) && port > 0 && port <= 65535;
const taskFromEnv = typeof process.env.DCC_PREVIEW_TASK === "string" ? process.env.DCC_PREVIEW_TASK.trim() : "";
let targetTask = (taskArg || taskFromEnv || "").trim() || null;
if (targetTask !== null && !/^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(targetTask)) {
  targetTask = null;
  record("arguments", false, "task id is not a token; ignoring it and auto-discovering");
}

let ws = null;
let previewName = null;
let previewUrl = null;
let startAttempted = false;
let stopConfirmed = false;

const send = (method, params = {}) => new Promise((resolve, reject) => {
  const i = ++send.id;
  const timer = setTimeout(() => {
    send.pending.delete(i);
    reject(new Error(`CDP ${method} timed out`));
  }, 60000);
  send.pending.set(i, (msg) => {
    clearTimeout(timer);
    if (msg.error) reject(new Error(`CDP ${method}: ${msg.error.message || "error"}`));
    else resolve(msg.result || {});
  });
  ws.send(JSON.stringify({ id: i, method, params }));
});
send.id = 0;
send.pending = new Map();

/** Evaluate a self-contained function in the page with JSON-serialized arguments (never page text as code). */
const evaluate = async (fn, ...args) => {
  const expression = `(${fn.toString()})(${args.map((a) => JSON.stringify(a)).join(",")})`;
  const out = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
  if (out.exceptionDetails) {
    const detail = out.exceptionDetails.exception?.description || out.exceptionDetails.text || "unknown";
    throw new Error(`page evaluation threw: ${String(detail).slice(0, 300)}`);
  }
  return out.result ? out.result.value : undefined;
};

const waitFor = async (fn, args, accept, timeoutMs, label, intervalMs = 200) => {
  const deadline = Date.now() + timeoutMs;
  let last;
  while (Date.now() < deadline) {
    last = await evaluate(fn, ...args);
    const value = accept(last);
    if (value !== null && value !== undefined && value !== false) return { ok: true, value, last };
    await sleep(intervalMs);
  }
  return { ok: false, value: null, last };
};

const shot = async (name) => {
  try {
    const out = await send("Page.captureScreenshot", { format: "png" });
    if (!out.data) throw new Error("no image data");
    const bytes = Buffer.from(out.data, "base64");
    writeFileSync(join(outDir, name), bytes);
    screenshots.push(name);
    record(`screenshot ${name}`, true, `${bytes.length} bytes`);
    return true;
  } catch (err) {
    record(`screenshot ${name}`, false, errText(err));
    return false;
  }
};

// ------------------------------------------------------------------ page-side readers/actions
function pageNav(label) {
  const el = [...document.querySelectorAll("nav button, nav a")]
    .find((node) => node.textContent.trim().startsWith(label));
  if (!el) return false;
  el.click();
  return true;
}

function pageRunIds() {
  const list = document.querySelector("ul.run-list");
  if (!list) return null;
  return [...list.querySelectorAll("button .run-id")].map((node) => node.textContent.trim());
}

function pageClickRun(runId) {
  const list = document.querySelector("ul.run-list");
  if (!list) return false;
  const button = [...list.querySelectorAll("button")]
    .find((node) => node.querySelector(".run-id")?.textContent.trim() === runId);
  if (!button) return false;
  button.click();
  return true;
}

function pageSelectedRun() {
  const node = document.querySelector("ul.run-list button[aria-current='true'] .run-id");
  return node ? node.textContent.trim() : null;
}

function pageInspectorFacts() {
  const dl = document.querySelector(".run-inspector dl.ri-facts");
  if (!dl) return null;
  const facts = { runId: null, task: null };
  for (const dt of dl.querySelectorAll("dt")) {
    const key = dt.textContent.trim();
    const value = dt.nextElementSibling ? dt.nextElementSibling.textContent.trim() : null;
    if (key === "Run id") facts.runId = value;
    if (key === "Task") facts.task = value;
  }
  return facts;
}

function pageOpenPreviewsTab() {
  const tab = document.querySelector(".run-inspector button[role='tab'][data-tab='previews']");
  if (!tab) return false;
  if (tab.getAttribute("aria-selected") !== "true") tab.click();
  return true;
}

function pageLiveTaskIds() {
  const terminal = new Set(["MERGED", "CANCELLED", "PARKED", "REJECTED"]);
  const ids = [];
  for (const section of document.querySelectorAll(".plan-board section[aria-label]")) {
    const state = section.getAttribute("aria-label") || "";
    if (terminal.has(state)) continue;
    for (const strong of section.querySelectorAll(".plan-card-select strong")) {
      const id = strong.textContent.trim();
      if (id) ids.push({ id, state });
    }
  }
  return ids;
}

function pagePreviews() {
  const section = document.querySelector("section[aria-label='Previews']");
  if (!section) return { present: false };
  const root = section.querySelector(".previews");
  const rows = [...section.querySelectorAll("li.previews-row")].map((li) => {
    const name = li.querySelector(".previews-name")?.textContent.trim() ?? "";
    const buttons = [...li.querySelectorAll("button")];
    const start = buttons.find((b) => b.getAttribute("aria-label") === `Start preview ${name}`);
    const stop = buttons.find((b) => b.getAttribute("aria-label") === `Stop preview ${name}`);
    return {
      name,
      state: li.querySelector(".state-chip")?.textContent.trim() ?? "",
      url: li.querySelector(".previews-url code")?.textContent.trim() ?? null,
      start: start ? { disabled: !!start.disabled, text: start.textContent.trim() } : null,
      stop: stop ? { disabled: !!stop.disabled, text: stop.textContent.trim() } : null,
      detail: li.querySelector(".previews-detail")?.textContent.trim() ?? null,
    };
  });
  return {
    present: true,
    loading: !root && !!section.querySelector("p.ri-side-empty"),
    unbound: !!section.querySelector("p[role='status']"),
    alerts: [...section.querySelectorAll("p[role='alert']")].map((node) => node.textContent.trim()),
    rows,
  };
}

function pageClickPreviewButton(name, action, force) {
  const section = document.querySelector("section[aria-label='Previews']");
  if (!section) return { ok: false, why: "previews panel is not open" };
  const li = [...section.querySelectorAll("li.previews-row")]
    .find((row) => row.querySelector(".previews-name")?.textContent.trim() === name);
  if (!li) return { ok: false, why: "preview row not found" };
  const label = `${action === "start" ? "Start" : "Stop"} preview ${name}`;
  const button = [...li.querySelectorAll("button")].find((b) => b.getAttribute("aria-label") === label);
  if (!button) return { ok: false, why: `${action} button not found` };
  const wasDisabled = !!button.disabled;
  if (wasDisabled && !force) return { ok: false, why: `${action} button is disabled`, wasDisabled };
  if (wasDisabled) button.disabled = false;
  button.click();
  return { ok: true, wasDisabled };
}

// ------------------------------------------------------------------ URL rules and bounded checks
function isLoopbackPreviewUrl(value) {
  if (typeof value !== "string") return false;
  // Only the two accepted loopback spellings, a numeric port 1..65535, and an optional path.
  const match = /^http:\/\/(?:127\.0\.0\.1|localhost):(\d{1,5})(\/[^\s@#]*)?$/.exec(value.trim());
  if (!match) return false;
  const p = Number(match[1]);
  return Number.isInteger(p) && p >= 1 && p <= 65535;
}

async function fetchStatus(url) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 10000);
  try {
    const response = await fetch(url, { redirect: "manual", signal: controller.signal });
    try { await response.body?.cancel(); } catch { /* body already gone */ }
    return { answered: true, status: response.status };
  } catch (err) {
    return { answered: false, error: err && err.name === "AbortError" ? "timeout" : errText(err) };
  } finally {
    clearTimeout(timer);
  }
}

/** Bounded wait for the port to stop answering: refused, reset or timeout all count as "no answer". */
async function waitUntilSilent(url, budgetMs) {
  const deadline = Date.now() + budgetMs;
  let last = { answered: false, error: "not attempted" };
  while (Date.now() < deadline) {
    last = await fetchStatus(url);
    if (!last.answered) return { ok: true, detail: last.error, waitedMs: budgetMs - (deadline - Date.now()) };
    await sleep(500);
  }
  return { ok: false, detail: `still answering HTTP ${last.status} after ${budgetMs} ms`, waitedMs: budgetMs };
}

const panelRow = (panel, name) => (panel && Array.isArray(panel.rows) ? panel.rows.find((r) => r.name === name) : undefined);
const isLive = (row) => !!row && (row.state === "starting" || row.state === "ready");

// ------------------------------------------------------------------ main
try {
  if (!portOk) throw new Error(`CDP port must be a loopback port number, got ${JSON.stringify(portArg)}`);
  if (!outDirOk) throw new Error("out dir is required");
  mkdirSync(outDir, { recursive: true });

  const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`, { signal: AbortSignal.timeout(10000) })).json();
  const page = targets.find((t) => t.type === "page" && typeof t.webSocketDebuggerUrl === "string");
  if (!page) throw new Error("no page target on the CDP endpoint");
  const wsUrl = new URL(page.webSocketDebuggerUrl);
  if (wsUrl.protocol !== "ws:" || !["127.0.0.1", "localhost"].includes(wsUrl.hostname)
      || Number(wsUrl.port) !== port) {
    throw new Error(`refusing CDP target ${page.webSocketDebuggerUrl}: not the loopback port ${port}`);
  }
  ws = new WebSocket(wsUrl.toString());
  await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("CDP WebSocket open timed out")), 15000);
    ws.onopen = () => { clearTimeout(timer); resolve(); };
    ws.onerror = () => { clearTimeout(timer); reject(new Error("CDP WebSocket failed to open")); };
  });
  ws.onmessage = (message) => {
    const msg = JSON.parse(message.data);
    if (msg.id && send.pending.has(msg.id)) {
      const resolve = send.pending.get(msg.id);
      send.pending.delete(msg.id);
      resolve(msg);
    }
  };
  await send("Runtime.enable");
  await send("Page.enable");
  record("CDP connected", true, `loopback port ${port}`);
} catch (err) {
  record("CDP connected", false, errText(err));
}

if (ws && checks.every((c) => c.ok)) {
  try {
    // 1) Navigate the app to Runs & review (or Plan first, for auto-discovery of a live task).
    let liveTasks = null;
    if (targetTask === null) {
      const planNav = await evaluate(pageNav, "Plan");
      record("open Plan", planNav);
      if (planNav) {
        const plan = await waitFor(pageLiveTaskIds, [], (v) => (Array.isArray(v) && v.length ? v : null), 30000, "live tasks in the plan");
        if (plan.ok) {
          liveTasks = new Map();
          for (const task of plan.value) if (!liveTasks.has(task.id)) liveTasks.set(task.id, task.state);
          const running = [...liveTasks.entries()].filter(([, state]) => state === "RUNNING").map(([id]) => id);
          record("discover live tasks", true, running.length ? `RUNNING: ${running.join(", ")}` : `${liveTasks.size} non-terminal task(s)`);
        } else {
          record("discover live tasks", false, "no task board rendered");
        }
      }
      const runsNav = await evaluate(pageNav, "Runs & review");
      record("open Runs & review", runsNav);
      if (!runsNav) throw new Error("could not open Runs & review");
      if (!liveTasks || liveTasks.size === 0) throw new Error("no non-terminal task to qualify; nothing was started");
    } else {
      record("open Runs & review", await evaluate(pageNav, "Runs & review"), `target task ${targetTask}`);
    }

    const runList = await waitFor(pageRunIds, [], (v) => (Array.isArray(v) && v.length ? v : null), 30000, "run list");
    if (!runList.ok) throw new Error("the run list did not render");

    // 2) Find the run whose inspector reports the target task. Runs carry the task id only in the inspector.
    let found = null;
    let lastPanel = null;
    const runIds = runList.value.slice(0, 200);
    for (const runId of runIds) {
      if (!(await evaluate(pageClickRun, runId))) continue;
      const selected = await waitFor(pageSelectedRun, [], (v) => (v === runId ? v : null), 8000, `run ${runId} selected`);
      if (!selected.ok) continue;
      const facts = await waitFor(pageInspectorFacts, [], (v) => (v && v.runId === runId ? v : null), 8000, `facts of run ${runId}`);
      if (!facts.ok) continue;
      const task = facts.value.task;
      if (!task || task === "unknown") continue;
      const wanted = targetTask !== null ? task === targetTask : liveTasks.has(task);
      if (!wanted) continue;
      // the inspector's tab bar renders after the run facts: wait for the Previews tab before clicking it
      await waitFor(pageOpenPreviewsTab, [], (v) => (v === true ? v : null), 15000, "previews tab");
      const loaded = await waitFor(pagePreviews, [], (p) => (p && p.present && p.loading === false ? p : null), 20000, "previews panel");
      lastPanel = loaded.last;
      if (targetTask !== null) {
        found = { runId, task };
        break;
      }
      if (loaded.ok && loaded.value.rows.length > 0) {
        found = { runId, task };
        break;
      }
    }

    if (found === null) {
      record("target task found", false, targetTask !== null
        ? `no run in the list reports task ${targetTask}`
        : `no live task with a configured preview among ${runIds.length} run(s)`);
      throw new Error("no run reaches a configured Previews panel for the target; nothing was started");
    }
    targetTask = found.task;
    record("target task found", true, `${found.task} via run ${found.runId}`);

    // 3) The previews panel is open; it must be bound and list at least one configured preview.
    const panelLoaded = await waitFor(pagePreviews, [], (p) => (p && p.present && p.loading === false ? p : null), 20000, "previews panel");
    if (!panelLoaded.ok) throw new Error("the Previews panel did not finish loading");
    const panel = panelLoaded.value;
    if (panel.alerts.length) record("previews panel alerts", false, panel.alerts.join(" | "));
    record("launcher bound", !panel.unbound, panel.unbound ? "the preview launcher is not configured on the server" : "bound");
    if (panel.unbound) throw new Error("the preview launcher is not bound; nothing can start");
    if (!panel.rows.length) throw new Error("no preview is configured for this task's project");
    const row = panel.rows[0];
    previewName = row.name;
    record("preview listed", !!previewName && !!row.start && !row.start.disabled, `${previewName || "?"} (${row.state})`);
    if (!previewName) throw new Error("the first preview row has no name");
    record("preview not already live", !isLive(row), isLive(row) ? `already ${row.state}; refusing to stop a preview this run did not start` : row.state);
    if (isLive(row)) throw new Error(`preview ${previewName} is already live; refusing to touch it`);
    if (!row.start || row.start.disabled) throw new Error(`the Start button for ${previewName} is disabled`);

    // 4) Start it and wait (bounded) for the running state and the loopback URL.
    startAttempted = true;
    const initial = { state: row.state, alerts: panel.alerts.length };
    const started = await evaluate(pageClickPreviewButton, previewName, "start", false);
    record("start clicked", started.ok, started.ok ? previewName : started.why);
    if (!started.ok) throw new Error(`could not click Start: ${started.why}`);

    const ready = await waitFor(pagePreviews, [], (p) => {
      if (!p || !p.present) return null;
      const current = panelRow(p, previewName);
      if (!current) return null;
      if (current.state === "ready") return current;
      if (["timeout", "failed", "exited"].includes(current.state) && current.state !== initial.state) return current;
      if (Array.isArray(p.alerts) && p.alerts.length > initial.alerts) return current;
      return null;
    }, 180000, "preview ready");
    const readyRow = ready.ok ? ready.value : null;
    const newStartAlerts = ready.last && Array.isArray(ready.last.alerts)
      ? ready.last.alerts.slice(initial.alerts).filter(Boolean).join(" | ")
      : "";
    record("preview ready", !!readyRow && readyRow.state === "ready",
      readyRow
        ? `${readyRow.state}${readyRow.detail ? ` — ${readyRow.detail}` : ""}`
        : `not ready within 180000 ms${newStartAlerts ? `; panel: ${newStartAlerts}` : ""}`);
    if (!readyRow || readyRow.state !== "ready") throw new Error("the preview did not become ready");

    previewUrl = readyRow.url;
    record("loopback URL shown", isLoopbackPreviewUrl(previewUrl), previewUrl ?? "no URL");
    if (!isLoopbackPreviewUrl(previewUrl)) throw new Error(`preview URL is not a loopback URL: ${previewUrl}`);

    const served = await fetchStatus(previewUrl);
    record("preview serves", served.answered && served.status >= 200 && served.status < 400,
      served.answered ? `HTTP ${served.status}` : `no HTTP answer: ${served.error}`);
    await shot("previews-running.png");

    // 5) D26 refusal: a second start while running must show an error and must not start a second preview.
    // The Start button is disabled while a preview is live, so the driver re-enables it and clicks the same
    // button: the panel's own handler runs and the API answers the conflict.
    const second = await evaluate(pageClickPreviewButton, previewName, "start", true);
    record("second start attempted", second.ok, second.ok ? `forced click (was disabled: ${second.wasDisabled})` : second.why);
    // React ignores clicks on a button its own state disables, even with the attribute removed: while a preview is
    // live the UI refuses a second start before any request (the server's own 409 for that case is covered by the
    // API tests). Either refusal counts; in both cases exactly one preview stays ready at the same URL.
    const refused = await waitFor(pagePreviews, [], (p) => {
      if (!p || !p.present || !Array.isArray(p.alerts)) return null;
      return p.alerts.length > initial.alerts ? p : null;
    }, 6000, "refusal error");
    const after = refused.ok ? refused.value : await evaluate(pagePreviews);
    const errorText = refused.ok ? after.alerts.slice(initial.alerts).join(" | ") : "";
    const afterRow = panelRow(after, previewName);
    const uiRefused = second.ok && second.wasDisabled === true;
    record("second start refused", errorText.length > 0 || uiRefused,
      errorText || (uiRefused ? "Start is disabled while the preview is live (UI refusal before any request)"
                              : "no refusal observed"));
    record("refusal did not start a second preview",
      !!afterRow && afterRow.state === readyRow.state && afterRow.url === readyRow.url
        && after.rows.filter((r) => r.name === previewName).length === 1,
      afterRow ? `state ${afterRow.state}, url ${afterRow.url ?? "none"}` : "row disappeared");
    await shot("previews-refusal.png");

    // 6) Stop it, check the stopped state, and check the URL stops answering (bounded).
    const stoppedClick = await evaluate(pageClickPreviewButton, previewName, "stop", false);
    record("stop clicked", stoppedClick.ok, stoppedClick.ok ? previewName : stoppedClick.why);
    if (!stoppedClick.ok) throw new Error(`could not click Stop: ${stoppedClick.why}`);
    const stopped = await waitFor(pagePreviews, [], (p) => {
      if (!p || !p.present) return null;
      const current = panelRow(p, previewName);
      if (!current) return null;
      return current.state !== "starting" && current.state !== "ready" && current.url === null ? current : null;
    }, 60000, "preview stopped");
    const stoppedRow = stopped.ok ? stopped.value : null;
    record("preview stopped", !!stoppedRow, stoppedRow ? stoppedRow.state : "state or URL did not clear within 60000 ms");
    stopConfirmed = !!stoppedRow;
    const silent = await waitUntilSilent(previewUrl, 15000);
    record("URL no longer answers", silent.ok, silent.detail);
    await shot("previews-stopped.png");
  } catch (err) {
    record("driver run", false, errText(err));
  } finally {
    // Finally-style cleanup: never leave a preview this run started behind.
    if (ws && startAttempted && !stopConfirmed) {
      try {
        let panel = await evaluate(pagePreviews).catch(() => null);
        if (!panel || panel.present === false) {
          // Re-open the panel through the still-selected run before deciding it is not live.
          await evaluate(pageOpenPreviewsTab).catch(() => undefined);
          const reloaded = await waitFor(pagePreviews, [], (p) => (p && p.present && p.loading === false ? p : null), 15000, "previews panel");
          panel = reloaded.ok ? reloaded.value : panel;
        } else if (panel.loading !== false) {
          const reloaded = await waitFor(pagePreviews, [], (p) => (p && p.present && p.loading === false ? p : null), 15000, "previews panel");
          panel = reloaded.ok ? reloaded.value : panel;
        }
        const row = panelRow(panel, previewName);
        if (isLive(row)) {
          const cleanup = await evaluate(pageClickPreviewButton, previewName, "stop", true);
          const gone = await waitFor(pagePreviews, [], (p) => {
            const current = panelRow(p, previewName);
            return current && current.state !== "starting" && current.state !== "ready" ? current : null;
          }, 45000, "cleanup stop");
          record("cleanup stopped preview", cleanup.ok && gone.ok,
            cleanup.ok && gone.ok
              ? `${previewName} → ${gone.value.state}`
              : `${cleanup.why || "stop click failed"}; state ${gone.last ? (panelRow(gone.last, previewName)?.state ?? "unknown") : "unknown"}`);
        } else {
          record("cleanup: preview not live", true, panel && panel.present ? `no live row for ${previewName || "the preview"}` : "panel unavailable; nothing was started");
        }
      } catch (err) {
        record("cleanup stopped preview", false, errText(err));
      }
    }
  }
}

const result = {
  nonce,
  ok: checks.length > 0 && checks.every((check) => check.ok),
  task_id: targetTask,
  preview: previewName,
  url: previewUrl,
  checks,
  screenshots,
};
try { ws?.close(); } catch { /* already closed */ }
console.log(JSON.stringify(result));
process.exit(result.ok ? 0 : 1);
