// Refreshed mobile gallery (R9A, AUTH8 §8): drives the headless Edge "phone" for mobile_gallery.py through the
// real pairing flow and screenshots Projects, project home, conversation, controls and goals. Read-only: it sends
// no message and runs no command. It uses Page.navigate only to the loopback gateway URL it is started with.
//
// Usage: node mobile_gallery_drive.mjs <cdp-port> <out-dir> <project> <gateway-port>
//
// New in R9A: the goals screen waits for a goal card's budget section (or the empty/pre-v4 state) and adds
// `nexus-mobile-goals-limits.png`, scrolled to the first budget section. Every fixed sleep in the old flow is
// replaced by a content wait.
//
// D26 refusal guard: the same deny-list is checked inside the click helper; the only click this driver makes is
// the legitimate Pair button (plus the self-test that proves a denied label is refused without touching the page).
//
// Selectors come from apps/desktop/src/mobile/PairScreen.tsx (#mt-pair-secret, "Pair", aria-label
// "Confirmation code", "Confirm the pairing"), GoalsScreen.tsx (article[aria-label^="Goal "],
// section[aria-label^="Budget and limits for"], "No goals yet", "Goals are not available for this project yet"),
// ProjectHome.tsx (aria-label "Emergency stop"/"Mission"), ConversationScreen.tsx (aria-label
// "Composer"/"Conversation"), ControlsScreen.tsx (aria-label "Reasoning effort"/"Owner controls") and
// ProjectsScreen.tsx (aria-label "Projects", "No projects").
import { writeFileSync } from "node:fs";
import { join } from "node:path";

const [portArg, outDir, project, gwArg] = process.argv.slice(2);
if (!gwArg) process.exit(0); // warm-up call: nothing to drive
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
const DENY_SELECTORS = [/\[type=['"]?submit/i, /start preview/i, /approve/i];

function guardReason(selector, label) {
  const text = String(label ?? "").trim();
  const sel = String(selector ?? "");
  if (DENY_SELECTORS.some((re) => re.test(sel))) return `selector ${sel}`;
  for (const re of DENY_LABELS) if (re.test(text)) return `label "${text}"`;
  return null;
}

function guardSelfTest() {
  const refused = ["Send", "Create goal", "Approve", "Accept", "Reject", "Pause", "Confirm"]
    .every((label) => guardReason("button", label) !== null);
  const allowed = guardReason("button", "Pair") === null && guardReason("button", "Refresh") === null;
  record("D26 guard self-test", refused && allowed,
    refused && allowed
      ? "refuses Send/Create goal/Approve/Accept/Reject/Pause/Confirm; allows the Pair button"
      : "the guard did not refuse a denied label or refused an allowed one");
}

// ------------------------------------------------------------------ CDP
const outDirOk = typeof outDir === "string" && outDir.trim() !== "";
const gw = typeof gwArg === "string" && /^\d{1,5}$/.test(gwArg) ? Number(gwArg) : NaN;
const gwOk = Number.isInteger(gw) && gw > 0 && gw <= 65535;
const port = typeof portArg === "string" && /^\d{1,5}$/.test(portArg) ? Number(portArg) : NaN;
const portOk = Number.isInteger(port) && port > 0 && port <= 65535;
const projectOk = typeof project === "string" && /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(project);
const route = (path) => `http://127.0.0.1:${gw}${path}`;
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
  const file = `nexus-mobile-${name}.png`;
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

const click = async (selector, text) => {
  const reason = guardReason(selector, text);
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
    .find((node) => (node.textContent || "").trim() === text && !node.disabled);
  if (!el) return false;
  el.click();
  return true;
}

function pagePathIs(path) {
  return location.pathname === path;
}

function pagePairState() {
  const input = document.querySelector("#mt-pair-secret");
  const button = [...document.querySelectorAll("button")].find((node) => node.textContent.trim() === "Pair");
  return {
    path: location.pathname,
    hasPair: !!button,
    pairDisabled: button ? !!button.disabled : null,
    secretLength: input ? input.value.length : 0,
    confirmCard: !!document.querySelector("section[aria-label='Confirm the pairing']"),
    code: (document.querySelector("[aria-label='Confirmation code']")?.textContent || "").trim() || null,
  };
}

function pageProjectsReady() {
  return !!document.querySelector("ul[aria-label='Projects']") || document.body.innerText.includes("No projects");
}

function pageProjectHomeReady() {
  return !!document.querySelector("section[aria-label='Emergency stop']")
    || !!document.querySelector("section[aria-label='Mission']");
}

function pageConversationReady() {
  return !!document.querySelector("section[aria-label='Composer']")
    || !!document.querySelector("[aria-label='Conversation']");
}

function pageControlsReady() {
  return !!document.querySelector("section[aria-label='Reasoning effort']")
    || !!document.querySelector("section[aria-label='Owner controls']");
}

function pageGoalsState() {
  const text = document.body ? document.body.innerText : "";
  return {
    cards: document.querySelectorAll("article[aria-label^='Goal ']").length,
    budgets: document.querySelectorAll("section[aria-label^='Budget and limits for']").length,
    empty: text.includes("No goals yet"),
    preV4: text.includes("Goals are not available for this project yet"),
    loading: /Loading goals/.test(text),
    errors: [...document.querySelectorAll("[role='alert']")].map((node) => node.textContent.trim()),
  };
}

function pageScrollFirstBudget() {
  const section = document.querySelector("section[aria-label^='Budget and limits for']");
  if (!section) return false;
  section.scrollIntoView({ block: "center" });
  return true;
}

function pageHasBudgetInView() {
  const section = document.querySelector("section[aria-label^='Budget and limits for']");
  if (!section) return false;
  const rect = section.getBoundingClientRect();
  return rect.height > 0 && rect.bottom > 0 && rect.top < innerHeight;
}

const goalsReady = (state) => (state && !state.loading
  && (state.budgets > 0 || state.empty || state.preV4 || state.errors.length > 0) ? state : null);

// ------------------------------------------------------------------ main
guardSelfTest();

try {
  if (!portOk) throw new Error(`CDP port must be a loopback port number, got ${JSON.stringify(portArg)}`);
  if (!outDirOk) throw new Error("out dir is required");
  if (!gwOk) throw new Error(`gateway port must be a loopback port number, got ${JSON.stringify(gwArg)}`);
  if (!projectOk) throw new Error(`project id is not a token, got ${JSON.stringify(project)}`);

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
    await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });

    // 1) Pairing page: wait for the prefilled Pair control instead of a fixed sleep.
    const pairScreen = await waitFor(pagePairState, [],
      (state) => (state && state.hasPair && state.secretLength > 0 ? state : null), 60000, "pairing screen");
    record("pairing screen", pairScreen.ok,
      pairScreen.ok ? `secret prefilled (${pairScreen.value.secretLength} chars)` : "the Pair button with a prefilled secret did not render");
    await shot("pairing");

    if (pairScreen.ok) {
      const paired = await click("button", "Pair");
      record("pair clicked", paired.ok, paired.ok ? "" : paired.why);
      const code = await waitFor(pagePairState, [],
        (state) => (state && ((state.confirmCard && state.code) || state.path !== "/app/pair") ? state : null),
        30000, "pairing confirmation code");
      record("pairing confirmation code", code.ok,
        code.ok
          ? (code.value.code ? `code ${code.value.code}` : "pairing completed before the code screen was captured")
          : "the confirmation code did not render");
      await shot("pairing-code");

      const confirmed = await waitFor(pagePathIs, ["/app/pair"],
        (onPair) => (onPair === false ? true : null), 90000, "workstation confirmation");
      record("pairing confirmed", confirmed.ok, confirmed.ok ? "the app left /app/pair" : "the app stayed on /app/pair");
    }
  } catch (err) {
    record("pairing flow", false, errText(err));
  }

  const safeProject = encodeURIComponent(project);
  const screens = [
    ["/app", pageProjectsReady, "projects"],
    [`/app/p/${safeProject}`, pageProjectHomeReady, "project-home"],
    [`/app/p/${safeProject}/chat`, pageConversationReady, "conversation"],
    [`/app/p/${safeProject}/controls`, pageControlsReady, "controls"],
  ];
  for (const [path, readyFn, name] of screens) {
    let outcome;
    try {
      await send("Page.navigate", { url: route(path) });
      const located = await waitFor(pagePathIs, [path], (value) => (value === true ? true : null), 45000,
        `${name} route`);
      const ready = located.ok
        ? await waitFor(readyFn, [], (value) => (value === true ? true : null), 45000, name)
        : { ok: false };
      outcome = { ok: located.ok && ready.ok, why: located.ok ? (ready.ok ? "" : `${name} content did not render`)
        : `the app did not reach ${path}` };
    } catch (err) {
      outcome = { ok: false, why: errText(err) };
    }
    record(`screen ${name}`, outcome.ok, outcome.ok ? "" : outcome.why);
    await shot(name);
  }

  // Goals screen: wait for a budget section, or record the empty/pre-v4 state.
  let goals = { ok: false, value: null };
  try {
    await send("Page.navigate", { url: route(`/app/p/${safeProject}/goals`) });
    const located = await waitFor(pagePathIs, [`/app/p/${safeProject}/goals`],
      (value) => (value === true ? true : null), 45000, "goals route");
    if (located.ok) goals = await waitFor(pageGoalsState, [], goalsReady, 45000, "goals screen");
    else goals = { ok: false, value: null, last: { why: "the app did not reach the goals route" } };
  } catch (err) {
    goals = { ok: false, value: null, last: { why: errText(err) } };
  }
  if (goals.ok) {
    const state = goals.value;
    const detail = state.budgets > 0
      ? `${state.cards} goal card(s); ${state.budgets} budget section(s)`
      : state.preV4 ? "goals are not available for this project yet (pre-v4)"
        : state.empty ? "no goals: the empty state is shown"
          : `errors: ${state.errors.join("; ")}`;
    record("goals screen", state.errors.length === 0, detail);
    await shot("goals");

    let limitsOk = true;
    let limitsDetail;
    if (state.budgets > 0) {
      const scrolled = await evaluate(pageScrollFirstBudget);
      const visible = scrolled
        ? await waitFor(pageHasBudgetInView, [], (value) => (value === true ? true : null), 15000, "budget in view")
        : { ok: false };
      limitsOk = scrolled && visible.ok;
      limitsDetail = limitsOk ? "scrolled to the first budget section" : "the first budget section did not scroll into view";
    } else {
      limitsDetail = state.preV4 ? "no goals (pre-v4); no budget section to scroll to"
        : state.empty ? "no goals; the empty state is shown"
          : "the goals screen reported an error; no budget section";
    }
    record("goals limits", limitsOk, limitsDetail);
  } else {
    record("goals screen", false, `the goals screen did not render: ${goals.last?.why || "unknown"}`);
    record("goals limits", false, "the goals screen did not render");
  }
  await shot("goals-limits");
}

for (const name of ["pairing", "pairing-code", "projects", "project-home", "conversation", "controls", "goals", "goals-limits"]) {
  const file = `nexus-mobile-${name}.png`;
  if (!screenshots.includes(file) && !checks.some((check) => check.name === `screenshot ${file}`)) {
    record(`screenshot ${file}`, false, "not captured");
  }
}

const result = {
  task: "R9A-mobile",
  project,
  gateway: `127.0.0.1:${gw}`,
  ok: checks.length > 0 && checks.every((check) => check.ok),
  checks,
  screenshots,
  last_page_text: await (async () => {
    try { return await evaluate(() => document.body.innerText.slice(0, 300)); } catch { return null; }
  })(),
};
try { ws?.close(); } catch { /* already closed */ }
console.log(JSON.stringify(result));
process.exit(result.ok ? 0 : 1);
