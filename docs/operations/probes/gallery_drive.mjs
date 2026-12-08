// Refreshed native gallery (R9A, AUTH8 §8; R14D adds the service health panel, the Codex card and the optional
// Checkpoints panel): screenshots every main NEXUS desktop section and the new qualification screens in the REAL
// build. Read-only: it switches views, opens one owner terminal, types a marker, closes that terminal, and submits
// nothing. It never starts or stops a service, preview or task.
//
// Usage: node gallery_drive.mjs <cdp-port> <dir> [tag]
//
// Files stay `nexus-<tag>-<name>.png` for every existing screen; new screens add their own names. The native
// run passes `active` or `idle` as the tag.
//
// D26 refusal guard: a deny-list of labels/selectors (Send, Create goal, Start preview, Approve, Cancel goal,
// Confirm, Pause/Resume, …) is checked inside the click helper. The only exception is the terminal close
// confirmation (`Confirm` inside `[role='dialog']`), which is the one confirmation this driver must use. A
// self-test at start proves the guard refuses a denied label without touching the page.
//
// Selectors come from the component sources:
//   apps/desktop/src/App.tsx:46-61 (nav sections), terminal/TerminalView.tsx (aria-label "Terminal",
//   "Terminal profile", .term-empty, .term-tab-state, .term-banner, role=dialog "Confirm terminal action"),
//   usage/UsageView.tsx (.usage2 .qu-window), views/ConnectionsView.tsx (aria-label "Coding harnesses"),
//   views/TeamBuilder.tsx (aria-label "Harness availability", fieldset "Principal/Worker harness"),
//   views/PlanView.tsx (.plan-graph-card, .plan-canvas/.plan-grid, .empty-title),
//   goals/GoalForm.tsx (form.gf, .gf-limits, input[aria-label=<LIMIT_LABELS>]),
//   views/PrincipalWorkspace.tsx (aria-label "Send as"), views/RunInspector.tsx (ul[aria-label='Runs'],
//   dl.ri-facts, role=tab data-tab='files'), review/FileBrowser.tsx (.fb-listing, .fb-status, .fb-entries),
//   health/ServiceHealth.tsx (section.panel "Service health", dl[aria-label='Keeper state'],
//   table[aria-label='Keeper services']), views/ConnectionsView.tsx (section[data-harness-detail='codex'],
//   tr[data-level] with .state-chip), and the R14B Checkpoints panel when the Runs view mounts one.
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const [portArg, outDir, tag = "state"] = process.argv.slice(2);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const checks = [];
const screenshots = [];

const record = (name, ok, detail = "") => {
  checks.push({ name, ok: !!ok, detail: String(detail).slice(0, 700) });
  return !!ok;
};
const errText = (err) => {
  if (err && err.cause && err.cause.code) return `${err.message || "error"} (${err.cause.code})`;
  return err && err.message ? String(err.message) : String(err);
};

// ------------------------------------------------------------------ D26 guard
const DENY_LABELS = [
  /^send(\b|$)/i, /^start preview/i, /^stop preview/i, /^approve/i, /^create goal/i, /^cancel goal/i,
  /^cancel(\b|$)/i, /^confirm(\b|$)/i, /^accept(\b|$)/i, /^reject(\b|$)/i, /^pause(\b|$)/i,
  /^resume(\b|$)/i, /^emergency stop/i, /^stop(\b|$)/i, /^delete(\b|$)/i, /^discard(\b|$)/i,
  /^remove(\b|$)/i, /^submit(\b|$)/i, /^apply(\b|$)/i,
];
const DENY_SELECTORS = [/form\.gf/i, /\[type=['"]?submit/i, /start preview/i, /stop preview/i, /approve/i];

/** Null when the click is allowed; a reason when the D26 guard refuses it. `allow` is only "terminal-confirm". */
function guardReason(selector, label, allow) {
  const text = String(label ?? "").trim();
  const sel = String(selector ?? "");
  if (allow === "terminal-confirm" && /^confirm$/i.test(text) && /\[role=['"]?dialog/.test(sel)) return null;
  if (DENY_SELECTORS.some((re) => re.test(sel))) return `selector ${sel}`;
  for (const re of DENY_LABELS) if (re.test(text)) return `label "${text}"`;
  return null;
}

// A start-time refusal check that never evaluates anything in the page.
function guardSelfTest() {
  const refused = ["Send", "Create goal", "Start preview", "Approve", "Cancel goal", "Confirm"]
    .every((label) => guardReason("button", label) !== null);
  const allowed = guardReason("button", "Goal") === null
    && guardReason("[role='dialog'] button", "Confirm", "terminal-confirm") === null;
  record("D26 guard self-test", refused && allowed,
    refused && allowed
      ? "refuses Send/Create goal/Start preview/Approve/Cancel goal/Confirm; allows Goal and the terminal close confirmation"
      : "the guard did not refuse a denied label or refused an allowed one");
}

// ------------------------------------------------------------------ CDP
const outDirOk = typeof outDir === "string" && outDir.trim() !== "";
const port = typeof portArg === "string" && /^\d{1,5}$/.test(portArg) ? Number(portArg) : NaN;
const portOk = Number.isInteger(port) && port > 0 && port <= 65535;
let ws = null;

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

const waitFor = async (fn, args, accept, timeoutMs, label, intervalMs = 250) => {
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
  const file = `nexus-${tag}-${name}.png`;
  try {
    const out = await send("Page.captureScreenshot", { format: "png" });
    if (!out.data) throw new Error("no image data");
    const bytes = Buffer.from(out.data, "base64");
    writeFileSync(join(outDir, file), bytes);
    screenshots.push(file);
    record(`screenshot ${file}`, true, `${bytes.length} bytes`);
    return true;
  } catch (err) {
    record(`screenshot ${file}`, false, errText(err));
    return false;
  }
};

const click = async (selector, text, opts = {}) => {
  const reason = guardReason(selector, text, opts.allow);
  if (reason) {
    record(`refused click ${JSON.stringify(String(text))}`, false, `D26 guard: ${reason}`);
    return { ok: false, refused: true, why: reason };
  }
  try {
    const clicked = await evaluate(pageClickText, selector, String(text));
    return { ok: clicked === true, refused: false, why: clicked === true ? "" : "no matching enabled element" };
  } catch (err) {
    return { ok: false, refused: false, why: errText(err) };
  }
};

// ------------------------------------------------------------------ page-side readers/actions
function pageClickText(selector, text) {
  const el = [...document.querySelectorAll(selector)]
    .find((node) => (node.textContent || "").trim().startsWith(text) && !node.disabled);
  if (!el) return false;
  el.click();
  return true;
}

function pageHas(selector) {
  return !!document.querySelector(selector);
}

function pageNav(label) {
  const el = [...document.querySelectorAll("nav button, nav a")]
    .find((node) => node.textContent.trim().startsWith(label));
  if (!el) return false;
  el.click();
  return true;
}

function pageActiveNav() {
  const el = document.querySelector("nav button[aria-current='page']");
  return el ? (el.getAttribute("aria-label") || el.textContent.trim()) : null;
}

function pageSetSelect(selector, value) {
  const el = document.querySelector(selector);
  if (!el) return { ok: false, why: `no element for ${selector}` };
  Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set.call(el, value);
  el.dispatchEvent(new Event("change", { bubbles: true }));
  return { ok: el.value === value, value: el.value };
}

function pageScroll(selector) {
  const el = document.querySelector(selector);
  if (!el) return false;
  el.scrollIntoView({ block: "start" });
  return true;
}

function pageScrollCenter(selector) {
  const el = document.querySelector(selector);
  if (!el) return false;
  el.scrollIntoView({ block: "center" });
  return true;
}

// Terminal (terminal/TerminalView.tsx).
function pageTerminalState() {
  const section = document.querySelector("section[aria-label='Terminal']");
  if (!section) return { present: false };
  const empty = section.querySelector(".term-empty");
  const tabs = [...section.querySelectorAll(".term-tab-state")].map((node) => node.textContent.trim());
  const banners = [...section.querySelectorAll(".term-banner strong")].map((node) => node.textContent.trim());
  const dialog = section.querySelector("[role='dialog'][aria-label='Confirm terminal action']");
  return {
    present: true,
    empty: empty ? empty.textContent.trim() : null,
    tabs,
    banners,
    pending: !!dialog,
    openDisabled: (() => {
      const button = [...section.querySelectorAll("button")].find((b) => b.textContent.trim() === "Open");
      return button ? !!button.disabled : null;
    })(),
  };
}

function pageTerminalLines() {
  const text = [...document.querySelectorAll(".xterm-rows")]
    .filter((node) => node.offsetParent)
    .map((node) => node.innerText)
    .join("\n");
  return text.split(/\r?\n/);
}

// Usage (usage/UsageView.tsx).
function pageUsageReady() {
  return !!document.querySelector(".usage2 .qu-window");
}

// Connections (views/ConnectionsView.tsx): the one card whose table names all four harnesses.
function pageHarnessOverview() {
  const card = document.querySelector("section[aria-label='Coding harnesses']");
  if (!card) return null;
  const rows = [...card.querySelectorAll("tbody tr[data-harness]")].map((tr) => ({
    key: tr.getAttribute("data-harness"),
    name: (tr.querySelector("th")?.textContent || "").trim(),
    status: (tr.querySelector(".state-chip")?.textContent || "").trim(),
  }));
  return { present: true, rows };
}

// Team Builder (views/TeamBuilder.tsx).
function pageTeamHarness() {
  const section = document.querySelector("section[aria-label='Harness availability']");
  if (!section) return null;
  const groups = [...section.querySelectorAll("fieldset.tb-harness-group")].map((fieldset) => ({
    label: fieldset.getAttribute("aria-label"),
    options: [...fieldset.querySelectorAll("li.tb-harness-option")].map((li) => ({
      key: li.getAttribute("data-harness"),
      available: li.getAttribute("data-available"),
    })),
  }));
  return { present: true, groups };
}

// Plan (views/PlanView.tsx).
function pagePlanGraphState() {
  const card = document.querySelector(".plan-graph-card");
  if (!card) return null;
  const empty = card.querySelector(".empty .empty-title");
  const graph = !!card.querySelector(".plan-canvas, .plan-grid, .plan-no-deps");
  const nodes = card.querySelectorAll(".plan-canvas [data-task-id], .plan-grid [data-task-id]").length;
  const boardItems = document.querySelectorAll(".plan-board section[aria-label] li").length;
  return {
    present: true,
    emptyTitle: empty ? empty.textContent.trim() : null,
    graph,
    nodes,
    boardItems,
  };
}

// Principal Goal mode (goals/GoalForm.tsx).
function pageGoalFormState() {
  const form = document.querySelector("form.gf");
  if (!form) return null;
  const limitInputs = [...form.querySelectorAll(".gf-limits input[aria-label]")]
    .map((node) => node.getAttribute("aria-label"));
  return {
    present: true,
    limits: limitInputs,
    limitCount: limitInputs.length,
    hasTitle: !!form.querySelector("#gf-title"),
  };
}

// Runs & review (views/RunInspector.tsx) and the Files tab (review/FileBrowser.tsx).
function pageRunIds() {
  const list = document.querySelector("ul[aria-label='Runs']");
  if (!list) return null;
  return [...list.querySelectorAll("button .run-id")].map((node) => node.textContent.trim());
}

function pageClickRun(runId) {
  const list = document.querySelector("ul[aria-label='Runs']");
  if (!list) return false;
  const button = [...list.querySelectorAll("button")]
    .find((node) => (node.querySelector(".run-id")?.textContent || "").trim() === runId);
  if (!button) return false;
  button.click();
  return true;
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

function pageOpenFilesTab() {
  const tab = document.querySelector(".run-inspector button[role='tab'][data-tab='files']");
  if (!tab) return false;
  if (tab.getAttribute("aria-selected") !== "true") tab.click();
  return true;
}

function pageFilesState() {
  const section = document.querySelector("section[aria-label='Files']");
  if (!section) return { present: false };
  const loading = !!section.querySelector(".fb-status");
  const listing = !!section.querySelector(".fb-listing");
  const entries = [...section.querySelectorAll(".fb-entries .fb-name")].map((node) => node.textContent.trim());
  return {
    present: true,
    loading,
    listing,
    entries,
    empty: !!section.querySelector(".fb-empty"),
    stateText: (section.querySelector(".fb-state")?.textContent || "").trim() || null,
    errors: [...section.querySelectorAll("[role='alert']")].map((node) => node.textContent.trim()),
    note: (section.querySelector(".fb-note")?.textContent || "").trim() || null,
  };
}

// Service health (health/ServiceHealth.tsx): read-only keeper state, or the old-API "not available" line.
function pageServiceHealth() {
  const panel = [...document.querySelectorAll("section.panel")]
    .find((node) => (node.querySelector(".panel-title")?.textContent || "").trim() === "Service health");
  if (!panel) return { present: false };
  const text = (panel.querySelector(".panel-body")?.textContent || "").trim();
  const services = [...panel.querySelectorAll("table[aria-label='Keeper services'] tbody tr")]
    .filter((tr) => !!tr.querySelector(".state-chip"))
    .map((tr) => ({
      name: (tr.querySelector("td:first-child")?.textContent || "").trim(),
      status: (tr.querySelector(".state-chip")?.textContent || "").trim(),
    }));
  return {
    present: true,
    loading: /^loading service health/i.test(text),
    unavailable: /service health not available/i.test(text),
    keeper: !!panel.querySelector("dl[aria-label='Keeper state']"),
    services,
  };
}

function pageScrollServiceHealth() {
  const panel = [...document.querySelectorAll("section.panel")]
    .find((node) => (node.querySelector(".panel-title")?.textContent || "").trim() === "Service health");
  if (!panel) return false;
  panel.scrollIntoView({ block: "center" });
  return true;
}

// Codex card (views/ConnectionsView.tsx): the measured detail block and its seven status levels.
function pageCodexCard() {
  const card = document.querySelector("section[data-harness-detail='codex']");
  if (!card) return { present: false };
  const levels = [...card.querySelectorAll("tr[data-level]")].map((tr) => ({
    key: tr.getAttribute("data-level"),
    label: (tr.querySelector("th")?.textContent || "").trim(),
    state: (tr.querySelector(".state-chip")?.textContent || "").trim(),
    detail: (tr.querySelector(".cv-level-detail")?.textContent || "").trim(),
  }));
  return {
    present: true,
    heading: (card.querySelector(".cv-detail-name")?.textContent || "").trim(),
    levels,
  };
}

// Checkpoints panel (R14B): optional; the driver screenshots it when the Runs view mounts one.
function pageCheckpointsPanel() {
  const all = [...document.querySelectorAll("section[aria-label='Checkpoints'], .checkpoints-panel")];
  const panel = all.find(Boolean) || [...document.querySelectorAll("section.panel")]
    .find((node) => (node.querySelector(".panel-title")?.textContent || "").trim() === "Checkpoints");
  if (!panel) return { present: false };
  const text = (panel.textContent || "").replace(/\s+/g, " ").trim();
  return {
    present: true,
    loading: /loading/i.test(text),
    unavailable: /checkpoints not available/i.test(text),
    rows: panel.querySelectorAll("tbody tr, ul > li").length,
    text: text.slice(0, 240),
  };
}

function pageScrollCheckpoints() {
  const panel = [...document.querySelectorAll("section[aria-label='Checkpoints'], .checkpoints-panel")]
    .find(Boolean) || [...document.querySelectorAll("section.panel")]
    .find((node) => (node.querySelector(".panel-title")?.textContent || "").trim() === "Checkpoints");
  if (!panel) return false;
  panel.scrollIntoView({ block: "center" });
  return true;
}

// ------------------------------------------------------------------ terminal typing
const terminalFocus = () => evaluate(() => {
  const area = [...document.querySelectorAll(".xterm-helper-textarea")]
    .filter((el) => el.closest(".xterm")?.offsetParent).pop();
  if (area) area.focus();
  return !!area;
});
const typeLine = async (line) => {
  if (!(await terminalFocus())) throw new Error("no focused xterm textarea");
  await send("Input.insertText", { text: line });
  await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, text: "\r" });
  await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
};

// ------------------------------------------------------------------ main
const SECTIONS = [
  ["Mission Control", "mission-control", "section[aria-label='Mission']"],
  ["Team", "team", "section[aria-label='Team topology']"],
  ["Activity", "activity", "section[aria-label='Activity view']"],
  ["Plan", "plan", ".plan-graph-card"],
  ["Runs & review", "runs", "ul[aria-label='Runs']"],
  ["Visual feedback", "visual-feedback", "section[aria-label='Capture running build']"],
  ["Quality", "quality", ".quality2"],
  ["Projects", "projects", ".page-body.projects"],
  ["Connections", "connections", "section[aria-label='Coding harnesses']"],
  ["Team Builder", "team-builder", "section[aria-label='Harness availability']"],
  ["Settings", "settings", ".settings2"],
];
const REQUIRED_SHOTS = [
  ...SECTIONS.map(([, name]) => name),
  "principal-chat", "principal-plan", "principal-goal",
  "terminal-empty", "terminal-owner", "terminal-closed", "usage", "connections-harnesses",
  "team-builder-harness", "plan-graph", "principal-goal-form", "review-files",
  "settings-service-health", "connections-codex",
];
const OWNER_OUTPUT = ["NEXUS", "GALLERY"].join("-");

guardSelfTest();

try {
  if (!portOk) throw new Error(`CDP port must be a loopback port number, got ${JSON.stringify(portArg)}`);
  if (!outDirOk) throw new Error("out dir is required");
  mkdirSync(outDir, { recursive: true });

  const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`, { signal: AbortSignal.timeout(10000) })).json();
  const page = targets.find((target) => target.type === "page" && typeof target.webSocketDebuggerUrl === "string");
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

if (ws && checks.every((check) => check.ok)) {
  try {
    const navReady = await waitFor(pageHas, ["nav"], (value) => (value === true ? true : null), 60000, "app nav");
    if (!navReady.ok) throw new Error("the app nav did not render");

    // 1) Every existing section, each after its content appears.
    for (const [label, name, marker] of SECTIONS) {
      const opened = await evaluate(pageNav, label);
      if (!opened) {
        record(`section ${name}`, false, `nav "${label}" was not found`);
        continue;
      }
      const ready = await waitFor(pageHas, [marker], (value) => (value === true ? true : null), 30000,
        `section ${name}`);
      const active = await evaluate(pageActiveNav);
      record(`section ${name}`, ready.ok, ready.ok ? `active nav ${active}` : `${marker} did not render`);
      await shot(name);
    }

    // 1b) R14D: Settings -> Runtime & resources, service health panel with its content (never a fixed sleep).
    const runtimeCategory = await click("button.set-nav-item", "Runtime & resources");
    record("settings runtime & resources", runtimeCategory.ok,
      runtimeCategory.ok ? "category opened" : runtimeCategory.why);
    const health = await waitFor(pageServiceHealth, [],
      (state) => (state && state.present && !state.loading && (state.keeper || state.unavailable) ? state : null),
      30000, "service health panel");
    if (health.ok) {
      const state = health.value;
      const detail = state.keeper
        ? `keeper state rendered; ${state.services.length} service(s)${state.services.length
          ? `: ${state.services.map((service) => `${service.name} ${service.status}`).join(", ")}` : ""}`
        : "the API has no /v1/services route: the panel reports service health not available";
      record("settings service health", true, detail);
      await evaluate(pageScrollServiceHealth);
    } else {
      record("settings service health", false, "the Service health panel did not render its content");
    }
    await shot("settings-service-health");

    // 2) Principal modes, then the Goal form with its limit inputs visible.
    // DECIDE9 §3 self-test: NEXUS_DRIVER_SELFTEST=break-principal removes the Principal composer and goal form in
    // the page (a deliberately broken fixture), so the three principal-mode checks must FAIL. Never set in normal runs.
    if (process.env.NEXUS_DRIVER_SELFTEST === "break-principal") {
      await evaluate(() => {
        const kill = () => document.querySelectorAll("textarea[aria-label='Message to the principal'], form.gf")
          .forEach((n) => n.remove());
        new MutationObserver(kill).observe(document.body, { childList: true, subtree: true });
        kill();
        return true;
      });
      record("selftest fixture armed", true, "break-principal");
    }
    const principal = await evaluate(pageNav, "Principal");
    record("section principal", principal, principal ? "" : "nav Principal was not found");
    if (principal) {
      await waitFor(pageHas, ["section[aria-label='Conversation with the principal']"],
        (value) => (value === true ? true : null), 30000, "principal workspace");
      for (const mode of ["Chat", "Plan", "Goal"]) {
        const picked = await click("[aria-label='Send as'] button", mode);
        if (!picked.ok) {
          record(`principal mode ${mode}`, false, picked.why);
          continue;
        }
        // 2026-12-08: these waits were not awaited, so `wanted.ok` read a pending Promise and every mode was reported
        // as "did not render" (a false failure).
        const wanted = mode === "Goal"
          ? await waitFor(pageGoalFormState, [], (form) => (form && form.present ? form : null), 20000, "goal form")
          : await waitFor(pageHas, ["textarea[aria-label='Message to the principal']"],
              (value) => (value === true ? true : null), 20000, `principal ${mode} composer`);
        record(`principal mode ${mode}`, wanted.ok, wanted.ok ? "" : `the ${mode} content did not render`);
        await shot(`principal-${mode.toLowerCase()}`);
      }

      const form = await waitFor(pageGoalFormState, [],
        (value) => (value && value.present && value.limitCount > 0 ? value : null), 20000, "goal form limits");
      if (form.ok) {
        await evaluate(pageScrollCenter, ".gf-limits");
        record("goal form limits visible", form.value.limitCount >= 6,
          `${form.value.limitCount} limit inputs: ${form.value.limits.join(", ")}`);
      } else {
        record("goal form limits visible", false, "the Goal form or its limit inputs did not render");
      }
      await shot("principal-goal-form");
    }

    // 3) Terminal: empty state, an owner session that prints the marker, then close with confirmation.
    const terminalNav = await evaluate(pageNav, "Terminal");
    record("open Terminal", terminalNav, terminalNav ? "" : "nav Terminal was not found");
    const empty = await waitFor(pageTerminalState, [],
      (state) => (state && state.present && state.empty ? state : null), 30000, "terminal empty state");
    record("terminal empty state", empty.ok, empty.ok ? empty.value.empty : "the empty state did not render");
    await shot("terminal-empty");

    if (empty.ok) {
      const profile = await evaluate(pageSetSelect, "select[aria-label='Terminal profile']", "owner");
      record("owner profile selected", profile.ok, profile.ok ? "owner" : (profile.why || "select failed"));
      const openButton = await click("button", "Open");
      record("open owner terminal", openButton.ok, openButton.ok ? "" : openButton.why);
      const banner = await waitFor(pageTerminalState, [],
        (state) => (state && state.present && state.banners.some((text) => /OWNER TERMINAL/.test(text)) ? state : null),
        60000, "owner banner");
      record("owner terminal banner", banner.ok, banner.ok ? banner.value.banners.join("; ") : "the OWNER TERMINAL banner did not appear");
      const prompt = await waitFor(pageTerminalLines, [],
        (lines) => (Array.isArray(lines) && lines.some((line) => line.includes("PS ")) ? lines : null),
        60000, "PowerShell prompt");
      record("owner shell prompt", prompt.ok, prompt.ok ? "PS prompt seen" : "the PowerShell prompt did not appear");

      await typeLine("Write-Output ('NEXUS'+'-GALLERY')");
      const output = await waitFor(pageTerminalLines, [],
        (lines) => (Array.isArray(lines) && lines.some((line) => line.trim() === OWNER_OUTPUT) ? lines : null),
        60000, "owner output line");
      record("owner terminal output", output.ok,
        output.ok ? `line "${OWNER_OUTPUT}"` : `no line equal to "${OWNER_OUTPUT}" (the echoed command is not it)`);
      await shot("terminal-owner");

      const closeTab = await click("button.term-tab-x", "×");
      record("request owner close", closeTab.ok, closeTab.ok ? "" : closeTab.why);
      const dialog = await waitFor(pageTerminalState, [],
        (state) => (state && state.pending ? state : null), 15000, "terminal close confirmation");
      record("close confirmation shown", dialog.ok, dialog.ok ? "dialog Confirm terminal action" : "the confirmation did not open");
      const confirmed = await click("[role='dialog'] button", "Confirm", { allow: "terminal-confirm" });
      record("confirm owner close", confirmed.ok, confirmed.ok ? "terminal close confirmation" : confirmed.why);
      const ended = await waitFor(pageTerminalState, [],
        (state) => (state && state.present && state.tabs.length > 0 && state.tabs.every((text) => /ended/.test(text))
          ? state : null), 60000, "owner session ended");
      record("owner session ended", ended.ok, ended.ok ? ended.value.tabs.join("; ") : "the session did not report ended");
      await shot("terminal-closed");
    } else {
      record("owner terminal output", false, "no empty terminal to open an owner session from");
      record("owner session ended", false, "no owner session was opened");
      await shot("terminal-owner");
      await shot("terminal-closed");
    }

    // 4) Usage.
    const usageNav = await evaluate(pageNav, "Usage");
    const usage = await waitFor(pageUsageReady, [], (value) => (value === true ? true : null), 30000, "usage view");
    record("usage view", usageNav && usage.ok, usage.ok ? "usage window rendered" : "the usage view did not render");
    await shot("usage");

    // 5) Connections scrolled to the harness overview (Antigravity, Codex, Kilo, Claude Code).
    const connNav = await evaluate(pageNav, "Connections");
    const harnesses = await waitFor(pageHarnessOverview, [],
      (value) => (value && value.present && value.rows.length > 0 ? value : null), 30000, "harness overview");
    if (harnesses.ok) {
      await evaluate(pageScroll, "section[aria-label='Coding harnesses']");
      const wanted = ["Antigravity", "Codex", "Kilo", "Claude Code"];
      const visible = wanted.filter((name) => harnesses.value.rows.some((row) => row.name === name));
      record("harness overview shows four", visible.length === wanted.length,
        `visible: ${visible.join(", ") || "none"}; all rows: ${harnesses.value.rows.map((row) => row.name).join(", ")}`);
    } else {
      record("harness overview shows four", false, "the Coding harnesses card did not render");
    }
    await shot("connections-harnesses");

    // 5b) R14D: the Codex card with its status levels (read-only; the card never installs or signs in).
    const codex = await waitFor(pageCodexCard, [],
      (value) => (value && value.present ? value : null), 30000, "codex card");
    if (codex.ok) {
      await evaluate(pageScrollCenter, "section[data-harness-detail='codex']");
      const levels = await waitFor(pageCodexCard, [],
        (value) => (value && value.present && value.levels.length > 0 ? value : null), 15000, "codex status levels");
      if (levels.ok) {
        record("codex card status levels", true,
          `${levels.value.levels.length} level(s): ${levels.value.levels.map((level) => `${level.label}=${level.state}`).join(", ")}`);
      } else {
        record("codex card status levels", false, "the Codex card rendered no status levels");
      }
    } else {
      record("codex card status levels", false, "the Codex card did not render (has host discovery run?)");
    }
    await shot("connections-codex");

    // 6) Team Builder scrolled to the harness selector (never submitted).
    const tbNav = await evaluate(pageNav, "Team Builder");
    const harnessSelector = await waitFor(pageTeamHarness, [],
      (value) => (value && value.present && value.groups.length > 0 ? value : null), 30000, "harness selector");
    if (harnessSelector.ok) {
      await evaluate(pageScroll, "section[aria-label='Harness availability']");
      const groups = harnessSelector.value.groups;
      const options = groups.reduce((total, group) => total + group.options.length, 0);
      record("team builder harness selector", groups.length >= 2 && options > 0,
        `${groups.map((group) => `${group.label} (${group.options.length})`).join("; ")}`);
    } else {
      record("team builder harness selector", false, "the Harness availability card did not render");
    }
    await shot("team-builder-harness");

    // 7) Plan dependency graph (empty state allowed and reported as "no plan").
    const planNav = await evaluate(pageNav, "Plan");
    const planCard = await waitFor(pagePlanGraphState, [],
      (value) => (value && value.present ? value : null), 30000, "plan graph card");
    if (planCard.ok) {
      await evaluate(pageScroll, ".plan-graph-card");
      const state = planCard.value;
      if (state.boardItems === 0 || (state.emptyTitle && /No (outstanding )?tasks to draw/.test(state.emptyTitle))) {
        record("plan dependency graph", true, `no plan: ${state.emptyTitle || "empty board"} (empty state)`);
      } else if (state.emptyTitle) {
        record("plan dependency graph", false, `the graph is not drawn: ${state.emptyTitle}`);
      } else {
        record("plan dependency graph", state.graph && state.nodes > 0,
          `${state.nodes} node(s), board items ${state.boardItems}`);
      }
    } else {
      record("plan dependency graph", false, "the dependency graph card did not render");
    }
    await shot("plan-graph");

    // 8) Runs & review: newest run with a task id, Files tab, listing.
    const runsNav = await evaluate(pageNav, "Runs & review");
    const runList = await waitFor(pageRunIds, [],
      (value) => (Array.isArray(value) ? value : null), 30000, "run list");
    if (!runsNav || !runList.ok) {
      record("review files", false, "the Runs & review list did not render");
      record("review checkpoints", false, "the Runs & review list did not render, so no task could be inspected");
      await shot("review-files");
    } else if (runList.value.length === 0) {
      record("review files", true, "no runs recorded; no run with a task id");
      record("review checkpoints", true, "no runs recorded; no task to inspect");
      await shot("review-files");
    } else {
      let chosen = null;
      for (const runId of runList.value.slice(0, 60)) {
        await evaluate(pageClickRun, runId);
        const facts = await waitFor(pageInspectorFacts, [],
          (value) => (value && value.runId === runId ? value : null), 15000, "run inspector facts");
        if (!facts.ok) continue;
        const task = (facts.value.task || "").trim();
        if (task && task !== "unknown") {
          chosen = { runId, task };
          break;
        }
      }
      if (!chosen) {
        record("review files", true, "no run with a task id; nothing to open");
        record("review checkpoints", true, "no run with a task id; no checkpoints to show");
        await shot("review-files");
      } else {
        const opened = await evaluate(pageOpenFilesTab);
        const files = await waitFor(pageFilesState, [],
          (value) => (value && value.present && !value.loading && value.listing ? value : null), 45000, "files listing");
        if (!files.ok) {
          record("review files", false, `the Files listing of ${chosen.runId} (task ${chosen.task}) did not load`);
        } else {
          const state = files.value;
          const ok = opened && state.errors.length === 0;
          const detail = state.entries.length > 0
            ? `${state.entries.length} entr${state.entries.length === 1 ? "y" : "ies"} (e.g. ${state.entries.slice(0, 4).join(", ")})`
            : state.empty ? "the listing is empty"
              : state.stateText ? state.stateText
                : state.errors.join("; ") || "listing rendered";
          record("review files", ok, `run ${chosen.runId} task ${chosen.task}: ${detail}`);
        }
        await shot("review-files");

        // 8b) R14D: the Checkpoints panel of the same task when this build mounts one. It is optional: an API
        // without the route, or a Runs view without the panel, is reported and not treated as a driver failure.
        const checkpointTab = await click("button[role='tab']", "Checkpoints");
        const checkpoints = await waitFor(pageCheckpointsPanel, [],
          (value) => (value && value.present && !value.loading ? value : null),
          checkpointTab.ok ? 15000 : 3000, "checkpoints panel");
        if (checkpoints.ok) {
          const state = checkpoints.value;
          const detail = state.unavailable
            ? "the panel reports checkpoints not available"
            : state.rows > 0 ? `${state.rows} checkpoint row(s)` : `rendered: ${state.text}`;
          record("review checkpoints", true, `run ${chosen.runId} task ${chosen.task}: ${detail}`);
          await evaluate(pageScrollCheckpoints);
          await shot("review-checkpoints");
        } else {
          record("review checkpoints", true, "no Checkpoints panel in this build (optional)");
        }
      }
    }
  } catch (err) {
    record("driver run", false, errText(err));
  }
}

for (const name of REQUIRED_SHOTS) {
  const file = `nexus-${tag}-${name}.png`;
  if (!screenshots.includes(file) && !checks.some((check) => check.name === `screenshot ${file}`)) {
    record(`screenshot ${file}`, false, "not captured");
  }
}

const result = {
  task: "R9A",
  tag,
  ok: checks.length > 0 && checks.every((check) => check.ok),
  checks,
  screenshots,
};
try { ws?.close(); } catch { /* already closed */ }
console.log(JSON.stringify(result));
process.exit(result.ok ? 0 : 1);
