// R8B (WS4): qualification driver for the NEXUS goal hierarchy and limits in the REAL desktop build.
// Usage: node goals_drive.mjs <cdp-port> <out-dir>
//
// The driver exercises the legitimate Principal workspace path only: it switches to Goal mode, fills the real
// GoalForm, submits through its "Create goal" button, reads the goal tree and inspector, and cancels both goals
// through the inspector's "Cancel goal" dialog. It also exercises the D26 refusal: an invalid mandate must show
// the inline error and keep "Create goal" disabled, and no command may be submitted.
//
// Constraints in this build shaped the flow (recorded in reports/R8B.md):
//   * GoalForm never takes a goal id; PrincipalWorkspace.createGoal generates it client-side (model.newGoalId).
//     The driver identifies the new goals by a per-run nonce embedded in their titles.
//   * A parent goal must be at a strictly higher level (store.py create_goal; GoalForm parentOptions). A level
//     `task` goal can therefore never be a parent, so the first goal is created at level `worker` and the child at
//     level `task` — the closest legal hierarchy that still contains a task-level goal.
//   * Goal mode has no "send as mission"/hand-off control to avoid; PrincipalWorkspace.createGoal always queues a
//     mission owner_message after goal_create. The driver reports that as a limitation (it cannot omit it without
//     changing code).
//   * The criterion is `owner_review`: it needs no task and stays pending, so a goal cannot complete (and lose its
//     Cancel control) while the driver is still qualifying it. An artifact criterion pointing at an existing file
//     would be satisfied by the evidence gate and complete the goal.
//
// Selectors come from apps/desktop/src/goals/GoalForm.tsx (#gf-title, aria-label "Mandate", "Max continuations",
// "Parent goal", "Criterion N kind/question", "Add criterion", "Create goal"), apps/desktop/src/goals/
// GoalInspector.tsx (article.gi-goal[data-goal-id], .gi-level-badge, .gi-spec-row[data-spec-key="mandate"],
// .gi-budget-row[data-limit-key="max_continuations"], .gi-budget-row[data-usage-key=...], "Cancel goal",
// role=dialog aria-label "Cancel goal <id>", "Confirm cancel"), model.ts (LIMIT_KEYS, USAGE_FIELDS) and
// views/PrincipalWorkspace.tsx (aria-label "Send as", .pw-goals-toggle, #pw-goals, .pw-goal-dock,
// .pw-goal-status, .pw-goal-mission).
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { randomUUID } from "node:crypto";

const [portArg, outDir] = process.argv.slice(2);
const nonce = `r8b-${randomUUID()}`;
const parentTitle = `R8B parent ${nonce}`;
const childTitle = `R8B child ${nonce}`;
const checks = [];
const screenshots = [];
const created = [];

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const record = (name, ok, detail = "") => {
  checks.push({ name, ok: !!ok, detail: String(detail).slice(0, 700) });
  return !!ok;
};
const errText = (err) => {
  if (err && err.cause && err.cause.code) return `${err.message || "error"} (${err.cause.code})`;
  return err && err.message ? String(err.message) : String(err);
};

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
function pageNavReady() {
  return !!document.querySelector("nav");
}

function pageNav(label) {
  const el = [...document.querySelectorAll("nav button, nav a")]
    .find((node) => node.textContent.trim().startsWith(label));
  if (!el) return false;
  el.click();
  return true;
}

function pagePrincipalReady() {
  return !!document.querySelector("section[aria-label='Conversation with the principal']")
    || !!document.querySelector(".principal.pw");
}

function pageClickGoalMode() {
  const group = document.querySelector("[aria-label='Send as']");
  if (!group) return { ok: false, why: "the send-as mode group is not present" };
  const button = [...group.querySelectorAll("button")].find((node) => node.textContent.trim() === "Goal");
  if (!button) return { ok: false, why: "no Goal mode button" };
  button.click();
  return { ok: true };
}

function pageClickShowContext() {
  const button = document.querySelector("[aria-label='Show context panel']");
  if (!button) return { ok: false, why: "no Show context panel button" };
  button.click();
  return { ok: true };
}

function pageSideIsOpen() {
  return !!document.querySelector("#pw-context");
}

function pageClickGoalsToggle() {
  if (document.querySelector("#pw-goals")) return { ok: true, already: true };
  const toggle = document.querySelector(".pw-goals-toggle");
  if (!toggle) return { ok: false, why: "no Goals panel toggle" };
  toggle.click();
  return { ok: true, already: false };
}

function pageGoalsBodyReady() {
  return !!document.querySelector("#pw-goals");
}

function pageInspectorState() {
  const tree = document.querySelector(".gi");
  const state = document.querySelector("p.gi-state");
  const error = document.querySelector(".gi-state-error .error");
  const loading = document.querySelector(".gi-loading");
  const ids = [...document.querySelectorAll("article.gi-goal[data-goal-id]")].map((el) => ({
    id: el.getAttribute("data-goal-id"),
    title: (el.querySelector(".gi-goal-title")?.textContent || "").trim(),
    state: el.getAttribute("data-state"),
    level: (el.querySelector(".gi-level-badge")?.textContent || "").trim(),
  }));
  return {
    tree: !!tree,
    stateText: state ? state.textContent.trim() : null,
    error: error ? error.textContent.trim() : null,
    loading: !!loading,
    ids,
  };
}

function pageGoalForm() {
  const form = document.querySelector("form.gf");
  if (!form) return { present: false };
  const levelLabel = [...form.querySelectorAll("label")]
    .find((label) => (label.querySelector("span")?.textContent || "").trim() === "Level");
  const level = levelLabel ? levelLabel.querySelector("select") : null;
  const parent = form.querySelector("select[aria-label='Parent goal']");
  const title = form.querySelector("#gf-title");
  const mandate = form.querySelector("input[aria-label='Mandate']");
  const continuations = form.querySelector("input[aria-label='Max continuations']");
  const submit = form.querySelector("button[type='submit']");
  const inlineError = form.querySelector("#gf-mandate-error");
  return {
    present: true,
    title: title ? title.value : null,
    level: level ? level.value : null,
    parent: parent ? parent.value : null,
    parentDisabled: parent ? parent.disabled : null,
    parentOptions: parent
      ? [...parent.options].map((option) => ({ value: option.value, text: option.textContent.trim() }))
      : [],
    mandate: mandate ? mandate.value : null,
    mandateInvalid: mandate ? mandate.getAttribute("aria-invalid") === "true" : null,
    mandateError: inlineError ? inlineError.textContent.trim() : null,
    maxContinuations: continuations ? continuations.value : null,
    errors: [...form.querySelectorAll("ul[aria-label='Goal form errors'] li")].map((n) => n.textContent.trim()),
    criteria: form.querySelectorAll("li.gf-criterion").length,
    createDisabled: submit ? submit.disabled : null,
    checkboxes: [...form.querySelectorAll("input[type='checkbox']")].length,
    dockCheckboxes: document.querySelectorAll(".pw-goal-dock input[type='checkbox']").length,
  };
}

function pageSetText(selector, value) {
  const el = document.querySelector(selector);
  if (!el) return { ok: false, why: `no element for ${selector}` };
  const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, "value").set.call(el, value);
  el.dispatchEvent(new Event("input", { bubbles: true }));
  return { ok: true, value: el.value };
}

function pageSetOutcome(value) {
  const label = [...document.querySelectorAll("form.gf label")]
    .find((node) => (node.querySelector("span")?.textContent || "").trim() === "Outcome");
  const el = label ? label.querySelector("textarea") : null;
  if (!el) return { ok: false, why: "no Outcome textarea" };
  Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(el, value);
  el.dispatchEvent(new Event("input", { bubbles: true }));
  return { ok: true, value: el.value };
}

function pageSetLevel(value) {
  const label = [...document.querySelectorAll("form.gf label")]
    .find((node) => (node.querySelector("span")?.textContent || "").trim() === "Level");
  const el = label ? label.querySelector("select") : null;
  if (!el) return { ok: false, why: "no Level select" };
  Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set.call(el, value);
  el.dispatchEvent(new Event("change", { bubbles: true }));
  return { ok: true, value: el.value };
}

function pageSetSelect(selector, value) {
  const el = document.querySelector(selector);
  if (!el) return { ok: false, why: `no element for ${selector}` };
  if (el.disabled) return { ok: false, why: `${selector} is disabled` };
  Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set.call(el, value);
  el.dispatchEvent(new Event("change", { bubbles: true }));
  return { ok: true, value: el.value };
}

function pageAddCriterion() {
  const button = [...document.querySelectorAll("form.gf button")]
    .find((node) => node.textContent.trim() === "Add criterion");
  if (!button) return false;
  button.click();
  return true;
}

function pageClickCreate() {
  const button = document.querySelector("form.gf button[type='submit']");
  if (!button) return { ok: false, why: "no Create goal button" };
  if (button.disabled) return { ok: false, why: "Create goal is disabled", disabled: true };
  button.click();
  return { ok: true, disabled: false };
}

/** D26 negative path: try the disabled button and a programmatic submit; the form's own guard must refuse. */
function pageForceSubmit() {
  const form = document.querySelector("form.gf");
  if (!form) return { ok: false, why: "no goal form" };
  const button = form.querySelector("button[type='submit']");
  if (button) button.click(); // no-op while disabled
  try {
    if (typeof form.requestSubmit === "function") form.requestSubmit();
    else form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
  } catch (err) {
    return { ok: true, detail: `requestSubmit refused: ${String(err && err.message ? err.message : err)}` };
  }
  return { ok: true, detail: "requestSubmit dispatched" };
}

function pageCreateStatus() {
  const status = document.querySelector(".pw-goal-status");
  const mission = document.querySelector(".pw-goal-mission");
  return {
    status: status ? status.textContent.trim() : null,
    missionError: mission ? mission.textContent.trim() : null,
  };
}

function pageFindGoalByTitle(title) {
  const el = [...document.querySelectorAll("article.gi-goal[data-goal-id]")]
    .find((node) => (node.querySelector(".gi-goal-title")?.textContent || "").trim() === title);
  return el ? el.getAttribute("data-goal-id") : null;
}

function pageGoalDetail(id) {
  const el = [...document.querySelectorAll("article.gi-goal[data-goal-id]")]
    .find((node) => node.getAttribute("data-goal-id") === id);
  if (!el) return null;
  const text = (selector) => {
    const node = el.querySelector(selector);
    return node ? node.textContent.trim() : null;
  };
  const usage = {};
  for (const key of ["continuations_used", "continuation_cooldown_s", "no_progress_limit",
                     "no_progress_streak", "next_eligible_utc"]) {
    usage[key] = text(`[data-usage-key="${key}"] dd`);
  }
  const item = el.closest("li.gi-goal-item");
  let children = [];
  if (item) {
    const list = [...item.children].find((child) => child.tagName === "UL" && child.classList.contains("gi-children"));
    if (list) {
      children = [...list.querySelectorAll("article.gi-goal[data-goal-id]")]
        .map((node) => node.getAttribute("data-goal-id"));
    }
  }
  return {
    id,
    state: el.getAttribute("data-state"),
    title: text(".gi-goal-title"),
    level: text(".gi-level-badge"),
    mandate: text("[data-spec-key='mandate'] dd"),
    maxContinuations: text("[data-limit-key='max_continuations'] dd"),
    budgetEmpty: !!el.querySelector(".gi-budget-empty"),
    usage,
    usageRows: el.querySelectorAll(".gi-budget-row[data-usage-key]").length,
    children,
  };
}

function pageGoalTreeRelation(parentId, childId) {
  const all = [...document.querySelectorAll("article.gi-goal[data-goal-id]")];
  const parent = all.find((node) => node.getAttribute("data-goal-id") === parentId);
  const child = all.find((node) => node.getAttribute("data-goal-id") === childId);
  if (!parent || !child) {
    return { parent: !!parent, child: !!child, nested: false };
  }
  const item = parent.closest("li.gi-goal-item");
  let nested = false;
  if (item) {
    const list = [...item.children].find((node) => node.tagName === "UL" && node.classList.contains("gi-children"));
    if (list) {
      nested = [...list.querySelectorAll("article.gi-goal[data-goal-id]")]
        .some((node) => node.getAttribute("data-goal-id") === childId);
    }
  }
  return {
    parent: true,
    child: true,
    nested,
    parentLevel: (parent.querySelector(".gi-level-badge")?.textContent || "").trim(),
    childLevel: (child.querySelector(".gi-level-badge")?.textContent || "").trim(),
  };
}

function pageGoalState(id) {
  const el = [...document.querySelectorAll("article.gi-goal[data-goal-id]")]
    .find((node) => node.getAttribute("data-goal-id") === id);
  return el ? el.getAttribute("data-state") : null;
}

function pageClickGoalButton(id, text) {
  const el = [...document.querySelectorAll("article.gi-goal[data-goal-id]")]
    .find((node) => node.getAttribute("data-goal-id") === id);
  if (!el) return { ok: false, why: "goal is not in the tree" };
  const button = [...el.querySelectorAll("button")].find((node) => node.textContent.trim() === text);
  if (!button) return { ok: false, why: `button "${text}" is not present` };
  button.scrollIntoView({ block: "center" });
  if (button.disabled) return { ok: false, why: `button "${text}" is disabled`, disabled: true };
  button.click();
  return { ok: true, disabled: false };
}

function pageDialogOpen(id) {
  return [...document.querySelectorAll("[role='dialog']")]
    .some((node) => node.getAttribute("aria-label") === `Cancel goal ${id}`);
}

function pageConfirmCancel(id) {
  const dialog = [...document.querySelectorAll("[role='dialog']")]
    .find((node) => node.getAttribute("aria-label") === `Cancel goal ${id}`);
  if (!dialog) return { ok: false, why: "cancel dialog is not open" };
  const button = [...dialog.querySelectorAll("button")].find((node) => node.textContent.trim() === "Confirm cancel");
  if (!button) return { ok: false, why: "no Confirm cancel button" };
  if (button.disabled) return { ok: false, why: "Confirm cancel is disabled" };
  button.click();
  return { ok: true };
}

function pageDismissDialogs() {
  let dismissed = 0;
  for (const dialog of document.querySelectorAll("[role='dialog']")) {
    const button = [...dialog.querySelectorAll("button")].find((node) => node.textContent.trim() === "Dismiss");
    if (button) {
      button.click();
      dismissed += 1;
    }
  }
  return dismissed;
}

function pageHas(selector) {
  return !!document.querySelector(selector);
}

function pageScrollTo(selector) {
  const el = document.querySelector(selector);
  if (!el) return false;
  el.scrollIntoView({ block: "center" });
  return true;
}

function pageScrollBudget(id) {
  const el = [...document.querySelectorAll("article.gi-goal[data-goal-id]")]
    .find((node) => node.getAttribute("data-goal-id") === id);
  const budget = el ? el.querySelector(".gi-budget") : null;
  if (!budget) return false;
  budget.scrollIntoView({ block: "center" });
  return true;
}

// ------------------------------------------------------------------ helpers
const usageTextOk = (value) => typeof value === "string" && value.trim() !== ""
  && (value.trim() === "not reported by the API" || !/^not reported/i.test(value.trim()));

async function cancelThroughUi(entry, timeoutMs = 45000) {
  const id = entry.id;
  if (!id) return { ok: false, why: "no goal id" };
  const state = await evaluate(pageGoalState, id);
  if (state === "cancelled" || state === "complete") return { ok: true, already: true, state };
  await evaluate(pageDismissDialogs);
  const click = await evaluate(pageClickGoalButton, id, "Cancel goal");
  if (!click.ok) return { ok: false, why: click.why };
  const dialog = await waitFor(pageDialogOpen, [id], (open) => (open === true ? true : null), 15000, "cancel dialog");
  if (!dialog.ok) return { ok: false, why: "the cancel dialog did not open" };
  const confirm = await evaluate(pageConfirmCancel, id);
  if (!confirm.ok) return { ok: false, why: confirm.why };
  const cancelled = await waitFor(pageGoalState, [id], (value) => (value === "cancelled" ? value : null),
    timeoutMs, "goal cancelled");
  if (!cancelled.ok) {
    return { ok: false, why: `the goal did not become cancelled within ${timeoutMs} ms (state ${cancelled.last ?? "unknown"})` };
  }
  return { ok: true, already: false, state: "cancelled" };
}

// ------------------------------------------------------------------ main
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
    // 1) Open the Principal workspace and the Goal mode form.
    const navReady = await waitFor(pageNavReady, [], (value) => (value === true ? true : null), 60000, "app nav");
    if (!navReady.ok) throw new Error("the app nav did not render");
    if (!record("open Principal", await evaluate(pageNav, "Principal"))) {
      throw new Error("could not open Principal");
    }
    await waitFor(pagePrincipalReady, [], (value) => (value === true ? true : null), 30000, "principal workspace");
    if (!record("principal workspace rendered", !!(await evaluate(pagePrincipalReady)), "")) {
      throw new Error("the Principal workspace did not render");
    }

    if (!(await evaluate(pageSideIsOpen))) {
      await evaluate(pageClickShowContext);
      await waitFor(pageSideIsOpen, [], (value) => (value === true ? true : null), 15000, "context panel");
    }
    record("context panel open", !!(await evaluate(pageSideIsOpen)), "");
    await evaluate(pageClickGoalsToggle);
    const goalsBody = await waitFor(pageGoalsBodyReady, [], (value) => (value === true ? true : null),
      15000, "goals panel body");
    record("goals panel opened", goalsBody.ok, goalsBody.ok ? "" : "the Goals panel did not expand");
    if (!goalsBody.ok) throw new Error("could not expand the Goals panel");
    const inspectorReady = await waitFor(pageInspectorState, [],
      (state) => (state && state.loading === false && (state.tree || state.stateText || state.error) ? state : null),
      30000, "goal inspector");
    if (!inspectorReady.ok) throw new Error("the goal inspector did not load");
    const inspector = inspectorReady.value;
    if (inspector.error) throw new Error(`the goals panel reports an error: ${inspector.error}`);
    if (inspector.stateText && /select a project/i.test(inspector.stateText)) {
      throw new Error("no project is selected in the desktop; the goals panel cannot be qualified");
    }
    if (inspector.stateText && /pre-?v4/i.test(inspector.stateText)) {
      throw new Error("this project's store predates goals (pre-v4); start the supervisor to migrate it");
    }
    const baselineIds = new Set(Array.isArray(inspector.ids) ? inspector.ids.map((goal) => goal.id) : []);
    record("goal tree readable", true,
      inspector.tree ? `${baselineIds.size} existing goal(s)` : (inspector.stateText || "empty tree"));

    const goalMode = await evaluate(pageClickGoalMode);
    record("Goal mode selected", goalMode.ok, goalMode.ok ? "" : goalMode.why);
    if (!goalMode.ok) throw new Error(goalMode.why);
    const formReady = await waitFor(pageGoalForm, [], (form) => (form && form.present ? form : null),
      15000, "goal form");
    if (!formReady.ok) throw new Error("the Goal form did not render");
    record("goal form rendered", true, "");
    record("no hand-off control in Goal mode", (await evaluate(pageGoalForm)).dockCheckboxes === 0,
      "GoalForm has no checkbox; PrincipalWorkspace.createGoal still queues a mission owner_message on create");

    // 2) Fill a valid draft, then exercise the D26 refusal on the mandate field.
    let step = await evaluate(pageSetText, "#gf-title", parentTitle);
    if (!record("fill title", step.ok, step.ok ? parentTitle : step.why)) throw new Error(step.why);
    step = await evaluate(pageSetOutcome, `Qualification run ${nonce}: parent goal for hierarchy and limits.`);
    if (!record("fill outcome", step.ok, step.ok ? "" : step.why)) throw new Error(step.why);
    step = await evaluate(pageSetLevel, "worker");
    if (!record("select parent level worker", step.ok && step.value === "worker", step.value ?? step.why)) {
      throw new Error(step.why || "level did not change");
    }
    if (!(await evaluate(pageAddCriterion))) throw new Error("the Add criterion button did not click");
    await waitFor(pageGoalForm, [], (form) => (form && form.criteria >= 1 ? form : null), 10000, "criterion row");
    step = await evaluate(pageSetSelect, "[aria-label='Criterion 1 kind']", "owner_review");
    if (!record("select owner_review criterion", step.ok && step.value === "owner_review", step.value ?? step.why)) {
      throw new Error(step.why || "criterion kind did not change");
    }
    await waitFor(pageHas, ["[aria-label='Criterion 1 question']"], (value) => (value === true ? true : null),
      10000, "criterion question");
    step = await evaluate(pageSetText, "[aria-label='Criterion 1 question']",
      `R8B ${nonce}: does the parent goal render correctly?`);
    if (!record("fill criterion question", step.ok, step.ok ? "" : step.why)) throw new Error(step.why);

    const validForm = await waitFor(pageGoalForm, [], (form) => (form && form.createDisabled === false ? form : null),
      15000, "valid draft");
    record("valid draft enables Create goal", validForm.ok, validForm.ok ? "" : "Create goal stayed disabled");
    if (!validForm.ok) throw new Error("a valid draft did not enable Create goal");

    const statusBefore = await evaluate(pageCreateStatus);
    step = await evaluate(pageSetText, "input[aria-label='Mandate']", "bad mandate");
    const refused = await waitFor(pageGoalForm, [],
      (form) => (form && form.mandateInvalid === true && form.mandateError ? form : null), 10000, "mandate refusal");
    record("invalid mandate is marked", refused.ok,
      refused.ok ? `${refused.value.mandateError} (aria-invalid=true)` : "no inline mandate error");
    record("invalid mandate disables Create goal", !!(refused.last && refused.last.createDisabled === true),
      refused.last ? `create disabled: ${refused.last.createDisabled}` : "no form");
    const forced = await evaluate(pageForceSubmit);
    record("refusal attempt dispatched", forced.ok, forced.detail || forced.why || "");
    await sleep(7000); // longer than the inspector's 5 s poll: a submitted goal would appear in the tree
    const afterRefusal = await evaluate(pageInspectorState);
    const refusalStatus = await evaluate(pageCreateStatus);
    const leaked = (Array.isArray(afterRefusal.ids) ? afterRefusal.ids : [])
      .filter((goal) => goal.title === parentTitle || goal.title === childTitle);
    record("invalid mandate submits no command", leaked.length === 0
      && (refusalStatus.status ?? null) === (statusBefore.status ?? null),
    `leaked goals: ${leaked.length}; status ${JSON.stringify(refusalStatus.status)}`);
    const refusalForm = await evaluate(pageGoalForm);
    record("refused form keeps its inputs", refusalForm.present && refusalForm.title === parentTitle
      && refusalForm.createDisabled === true, `title ${JSON.stringify(refusalForm.title)}`);
    await evaluate(pageScrollTo, "input[aria-label='Mandate']").catch(() => undefined);
    await shot("goals-refusal.png");

    // 3) Create the parent goal.
    step = await evaluate(pageSetText, "input[aria-label='Mandate']", "APPR4");
    await waitFor(pageGoalForm, [],
      (form) => (form && form.mandateError === null && form.createDisabled === false ? form : null),
      15000, "mandate accepted");
    step = await evaluate(pageSetText, "input[aria-label='Max continuations']", "2");
    const withLimit = await waitFor(pageGoalForm, [],
      (form) => (form && form.maxContinuations === "2" && form.createDisabled === false ? form : null),
      15000, "max_continuations=2");
    record("form accepts max_continuations 2", withLimit.ok, withLimit.ok ? "" : "the limit was not accepted");
    if (!withLimit.ok) throw new Error("could not set max_continuations");

    const parentEntry = { role: "parent", title: parentTitle, id: null, clicked: false };
    created.push(parentEntry);
    const parentClick = await evaluate(pageClickCreate);
    parentEntry.clicked = parentClick.ok;
    record("parent create clicked", parentClick.ok, parentClick.ok ? parentTitle : parentClick.why);
    if (!parentClick.ok) throw new Error(parentClick.why);
    const parentFound = await waitFor(pageFindGoalByTitle, [parentTitle],
      (id) => (typeof id === "string" && id ? id : null), 90000, "parent goal in the tree");
    if (!parentFound.ok) throw new Error("the parent goal did not appear in the goal tree");
    parentEntry.id = parentFound.value;
    const parentStatus = await waitFor(pageCreateStatus, [],
      (value) => (value && typeof value.status === "string" && value.status.includes(parentFound.value) ? value : null),
      20000, "parent creation status");
    record("parent goal created", !!parentEntry.id && !baselineIds.has(parentEntry.id), parentEntry.id);
    record("parent creation confirmed", parentStatus.ok,
      parentStatus.ok ? parentStatus.value.status : "no accepted status text");
    const parentDetail = await waitFor(pageGoalDetail, [parentEntry.id],
      (detail) => (detail && detail.state === "active" ? detail : null), 15000, "active parent");
    record("parent active at level worker", !!(parentDetail.value && parentDetail.value.level === "worker"),
      parentDetail.value ? `${parentDetail.value.state} / ${parentDetail.value.level}` : "no detail");

    // 4) Create the child goal under the parent (level task; the parent must be strictly higher).
    const reset = await waitFor(pageGoalForm, [], (form) => (form && form.title === "" ? form : null),
      20000, "form reset");
    if (!reset.ok) throw new Error("the goal form did not reset after creation");
    step = await evaluate(pageSetText, "#gf-title", childTitle);
    if (!record("fill child title", step.ok, step.ok ? childTitle : step.why)) throw new Error(step.why);
    step = await evaluate(pageSetOutcome, `Qualification run ${nonce}: child goal under the parent.`);
    if (!record("fill child outcome", step.ok, step.ok ? "" : step.why)) throw new Error(step.why);
    step = await evaluate(pageSetLevel, "task");
    if (!record("select child level task", step.ok && step.value === "task", step.value ?? step.why)) {
      throw new Error(step.why || "level did not change");
    }
    const parentOffered = await waitFor(pageGoalForm, [],
      (form) => (form && form.parentOptions.some((option) => option.value === parentEntry.id) ? form : null),
      30000, "parent option offered");
    record("parent offered by the form", parentOffered.ok,
      parentOffered.ok ? `${parentOffered.value.parentOptions.length} option(s)` : "the new parent is not selectable");
    if (!parentOffered.ok) throw new Error("the parent goal is not offered as a parent");
    step = await evaluate(pageSetSelect, "form.gf select[aria-label='Parent goal']", parentEntry.id);
    if (!record("select parent goal", step.ok && step.value === parentEntry.id, step.value ?? step.why)) {
      throw new Error(step.why || "parent did not change");
    }
    step = await evaluate(pageSetText, "input[aria-label='Mandate']", "APPR4");
    if (!record("child mandate APPR4", step.ok, step.ok ? "" : step.why)) throw new Error(step.why);
    step = await evaluate(pageSetText, "input[aria-label='Max continuations']", "2");
    if (!record("child max_continuations 2", step.ok && step.value === "2", step.value ?? step.why)) {
      throw new Error(step.why || "limit did not change");
    }
    if (!(await evaluate(pageAddCriterion))) throw new Error("the Add criterion button did not click for the child");
    await waitFor(pageGoalForm, [], (form) => (form && form.criteria >= 1 ? form : null), 10000, "child criterion row");
    step = await evaluate(pageSetSelect, "[aria-label='Criterion 1 kind']", "owner_review");
    if (!record("child owner_review criterion", step.ok && step.value === "owner_review", step.value ?? step.why)) {
      throw new Error(step.why || "criterion kind did not change");
    }
    await waitFor(pageHas, ["[aria-label='Criterion 1 question']"], (value) => (value === true ? true : null),
      10000, "child question");
    step = await evaluate(pageSetText, "[aria-label='Criterion 1 question']",
      `R8B ${nonce}: does the child goal render under its parent?`);
    if (!record("fill child criterion question", step.ok, step.ok ? "" : step.why)) throw new Error(step.why);

    const childForm = await waitFor(pageGoalForm, [],
      (form) => (form && form.createDisabled === false && form.parent === parentEntry.id && form.level === "task"
        ? form : null), 15000, "valid child draft");
    record("valid child draft", childForm.ok,
      childForm.value ? `level ${childForm.value.level}, parent set` : "the child draft is not valid");
    if (!childForm.ok) throw new Error("a valid child draft did not enable Create goal");

    const childEntry = { role: "child", title: childTitle, id: null, clicked: false };
    created.push(childEntry);
    const childClick = await evaluate(pageClickCreate);
    childEntry.clicked = childClick.ok;
    record("child create clicked", childClick.ok, childClick.ok ? childTitle : childClick.why);
    if (!childClick.ok) throw new Error(childClick.why);
    const childFound = await waitFor(pageFindGoalByTitle, [childTitle],
      (id) => (typeof id === "string" && id ? id : null), 90000, "child goal in the tree");
    if (!childFound.ok) throw new Error("the child goal did not appear in the goal tree");
    childEntry.id = childFound.value;
    const childStatus = await waitFor(pageCreateStatus, [],
      (value) => (value && typeof value.status === "string" && value.status.includes(childFound.value) ? value : null),
      20000, "child creation status");
    record("child goal created", !!childEntry.id && !baselineIds.has(childEntry.id), childEntry.id);
    record("child creation confirmed", childStatus.ok,
      childStatus.ok ? childStatus.value.status : "no accepted status text");
    await evaluate(pageScrollTo, ".pw-goal-status").catch(() => undefined);
    await shot("goals-created.png");

    // 5) The tree must show the child under the parent, with both levels.
    const relation = await waitFor(pageGoalTreeRelation, [parentEntry.id, childEntry.id],
      (value) => (value && value.nested === true ? value : null), 30000, "child nested under parent");
    record("tree nests child under parent", relation.ok,
      relation.value ? `${parentEntry.id} (${relation.value.parentLevel}) > ${childEntry.id} (${relation.value.childLevel})`
        : `nested=false; parent ${relation.last?.parent ?? false}, child ${relation.last?.child ?? false}`);
    await evaluate(pageScrollTo, `article.gi-goal[data-goal-id='${childEntry.id}']`).catch(() => undefined);
    await shot("goals-tree.png");

    // 6) The inspector shows the mandate, the limit and the usage block (value or "not reported by the API").
    const inspected = await waitFor(pageGoalDetail, [parentEntry.id],
      (detail) => (detail && detail.mandate !== null && detail.maxContinuations !== null ? detail : null),
      30000, "parent inspector detail");
    const parentInspector = inspected.value;
    record("inspector shows the mandate", !!(parentInspector && parentInspector.mandate === "APPR4"),
      parentInspector ? String(parentInspector.mandate) : "no inspector detail");
    record("inspector shows max_continuations 2", !!(parentInspector && parentInspector.maxContinuations === "2"),
      parentInspector ? String(parentInspector.maxContinuations) : "no inspector detail");
    const usage = (parentInspector && parentInspector.usage) || {};
    const usageKeys = ["continuations_used", "continuation_cooldown_s", "no_progress_limit",
                       "no_progress_streak", "next_eligible_utc"];
    const usageOk = !!parentInspector && parentInspector.usageRows === 5
      && usageKeys.every((key) => usageTextOk(usage[key]));
    record("inspector usage block complete", usageOk,
      parentInspector ? usageKeys.map((key) => `${key}=${usage[key] ?? "missing"}`).join("; ") : "no inspector detail");
    await evaluate(pageScrollBudget, parentEntry.id).catch(() => undefined);
    await shot("goals-inspector.png");
    const childInspector = await evaluate(pageGoalDetail, childEntry.id);
    record("child inspector level task", !!(childInspector && childInspector.level === "task"),
      childInspector ? String(childInspector.level) : "no inspector detail");

    // 7) Cancel both goals through the UI, child first, then parent.
    const childCancel = await cancelThroughUi(childEntry);
    record("child goal cancelled", childCancel.ok, childCancel.ok ? childCancel.state : childCancel.why);
    const parentCancel = await cancelThroughUi(parentEntry);
    record("parent goal cancelled", parentCancel.ok, parentCancel.ok ? parentCancel.state : parentCancel.why);
    const childState = await evaluate(pageGoalState, childEntry.id);
    const parentState = await evaluate(pageGoalState, parentEntry.id);
    record("both goals show cancelled", childState === "cancelled" && parentState === "cancelled",
      `child ${childState}; parent ${parentState}`);
    await evaluate(pageScrollTo, `article.gi-goal[data-goal-id='${parentEntry.id}']`).catch(() => undefined);
    await shot("goals-cancelled.png");
  } catch (err) {
    record("driver run", false, errText(err));
  } finally {
    // Never leave a goal this run created active, even after an earlier failure.
    if (ws) {
      for (const entry of [...created].reverse()) { // child first
        try {
          let id = entry.id;
          if (!id) id = await evaluate(pageFindGoalByTitle, entry.title);
          if (!id) {
            record(`cleanup ${entry.role}`, true, "no goal with this run's title exists in the tree");
            continue;
          }
          entry.id = id;
          const outcome = await cancelThroughUi(entry);
          if (outcome.already) {
            // Already cancelled by the main flow: nothing to undo, no extra check.
            continue;
          }
          record(`cleanup cancelled ${entry.role}`, outcome.ok,
            outcome.ok ? id : `${id}: ${outcome.why}`);
        } catch (err) {
          record(`cleanup cancelled ${entry.role}`, false, errText(err));
        }
      }
    }
  }
}

const result = {
  nonce,
  ok: checks.length > 0 && checks.every((check) => check.ok),
  goals: created.map((entry) => ({ role: entry.role, id: entry.id, title: entry.title })),
  checks,
  screenshots,
};
try { ws?.close(); } catch { /* already closed */ }
console.log(JSON.stringify(result));
process.exit(result.ok ? 0 : 1);
