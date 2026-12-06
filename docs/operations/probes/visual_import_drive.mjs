// R8C (WS2 remainder): qualification driver for Visual feedback external-screenshot import, before/after comparison
// and task linking in the REAL desktop build. Usage:
//   node visual_import_drive.mjs <cdp-port> <out-dir> <task-id>
//
// The image comes from `docs/operations/probes/fixtures/visual-import-sample.png` (resolved from this file's own
// directory) and is put on the file input with CDP DOM.setFileInputFiles. The flow is:
//   1. D26 refusal first: a tiny `.txt` written into <out-dir> must be refused with the component's message and
//      must create no imported record (no "Imported:" text, no annotation canvas, same capture count);
//   2. import the PNG, draw one box on the annotation canvas with Input.dispatchMouseEvent, and open before/after
//      with an existing server capture in the import panel;
//   3. open the same capture in the gallery, link its feedback draft to <task-id> through "Link to task", and check
//      the draft shows the link.
//
// The driver NEVER clicks a send/submit control: both drafts are left unsent (the run ends without a command).
// The refusal is done before the legitimate import so "no record was created" is unambiguous.
//
// Selectors come from apps/desktop/src/views/VisualView.tsx (ImportPanel, CaptureDetail), AnnotationCanvas.tsx
// (`[data-testid="ac-overlay"]`, `.ac-list`) and importImage.ts (the refusal message). CDP methods used:
// Runtime.evaluate, Input.dispatchMouseEvent, Page.captureScreenshot, Runtime.enable, Page.enable,
// DOM.getDocument/DOM.querySelector/DOM.setFileInputFiles (the last three for the file input only). Node >= 22
// built-ins only (fetch, WebSocket, fs, path, url, crypto). One JSON result is printed last; exit 0 only when every
// check passed.
import { mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { randomUUID } from "node:crypto";

const [portArg, outDir, taskArg] = process.argv.slice(2);
const nonce = `r8c-${randomUUID()}`;
const checks = [];
const screenshots = [];

const sleep = (ms) => new Promise((resolveFn) => setTimeout(resolveFn, ms));
const record = (name, ok, detail = "") => {
  checks.push({ name, ok: !!ok, detail: String(detail).slice(0, 700) });
  return !!ok;
};
const errText = (err) => {
  if (err && err.cause && err.cause.code) return `${err.message || "error"} (${err.cause.code})`;
  return err && err.message ? String(err.message) : String(err);
};

const here = dirname(fileURLToPath(import.meta.url));
const fixturePath = resolve(here, "fixtures", "visual-import-sample.png");
const outDirOk = typeof outDir === "string" && outDir.trim() !== "";
const outAbs = outDirOk ? resolve(outDir) : null;
const refusalPath = outAbs ? join(outAbs, "visual-import-refusal.txt") : null;
const WRONG_TYPE = "Only PNG or JPEG images can be imported.";
const PNG_MAGIC = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];

const port = typeof portArg === "string" && /^\d{1,5}$/.test(portArg) ? Number(portArg) : NaN;
const portOk = Number.isInteger(port) && port > 0 && port <= 65535;
const taskFromEnv = typeof process.env.DCC_VISUAL_TASK === "string" ? process.env.DCC_VISUAL_TASK.trim() : "";
const targetTask = (taskArg || taskFromEnv || "").trim();
const taskOk = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/.test(targetTask);

const FILE_INPUT = 'input[type="file"][aria-label="Screenshot file"]';
const COMPARE_SELECT = 'select[aria-label="Compare imported screenshot with capture"]';
const TASK_SELECT = 'select[aria-label="Link to task"]';
const MAX_FIXTURE_BYTES = 50 * 1024;

let ws = null;
let fixtureBytes = null;
let refusal = null;
let imported = null;
let comparison = null;
let compareCapture = null;
let taskLink = null;

const send = (method, params = {}) => new Promise((resolveFn, rejectFn) => {
  const i = ++send.id;
  const timer = setTimeout(() => {
    send.pending.delete(i);
    rejectFn(new Error(`CDP ${method} timed out`));
  }, 60000);
  send.pending.set(i, (msg) => {
    clearTimeout(timer);
    if (msg.error) rejectFn(new Error(`CDP ${method}: ${msg.error.message || "error"}`));
    else resolveFn(msg.result || {});
  });
  ws.send(JSON.stringify({ id: i, method, params }));
});
send.id = 0;
send.pending = new Map();

/** Evaluate a self-contained function with JSON-serialized arguments; page text is never treated as code. */
const evaluate = async (fn, ...args) => {
  const expression = `(${fn.toString()})(${args.map((value) => JSON.stringify(value)).join(",")})`;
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
    writeFileSync(join(outAbs, name), bytes);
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

/** State of the ImportPanel: what was imported, the refusal alert, the box tool and the annotations. */
function pageImportState() {
  const section = document.querySelector("section[aria-label='Import an external screenshot']");
  if (!section) return null;
  const input = section.querySelector('input[type="file"][aria-label="Screenshot file"]');
  const importedLine = [...section.querySelectorAll("p.vv-muted")]
    .map((node) => node.textContent.trim())
    .find((text) => text.startsWith("Imported:"));
  const alert = section.querySelector("p[role='alert']");
  const img = section.querySelector('img[alt="Imported screenshot (annotation base)"]');
  const compareSelect = section.querySelector('select[aria-label="Compare imported screenshot with capture"]');
  const box = [...section.querySelectorAll("[aria-label='Imported screenshot annotation tools'] button")]
    .find((button) => button.textContent.trim() === "Box");
  return {
    input: !!input,
    imported: importedLine || null,
    alert: alert ? alert.textContent.trim() : null,
    canvas: !!section.querySelector(".ac-root"),
    image: img ? { alt: img.getAttribute("alt"), src: img.getAttribute("src") } : null,
    annotations: [...section.querySelectorAll(".ac-list li")].map((li) => ({
      kind: li.querySelector(".ac-item-kind")?.textContent.trim() ?? "",
      text: li.querySelector(".ac-item-text")?.textContent.trim() ?? "",
    })),
    boxPressed: box ? box.getAttribute("aria-pressed") : null,
    compareOptions: compareSelect
      ? [...compareSelect.options].map((option) => ({ value: option.value, text: option.textContent.trim() }))
      : [],
    compareValue: compareSelect ? compareSelect.value : null,
  };
}

function pageCompareState() {
  const section = document.querySelector("section[aria-label='Import an external screenshot']");
  if (!section) return null;
  const block = section.querySelector(".vv-compare");
  if (!block) return { present: false };
  const slider = block.querySelector('input[type="range"][aria-label="Before/after split"]');
  return {
    present: true,
    alts: [...block.querySelectorAll("img")].map((img) => img.getAttribute("alt")),
    split: slider ? slider.value : null,
    ariaNow: slider ? slider.getAttribute("aria-valuenow") : null,
    modes: [...block.querySelectorAll('button[aria-pressed="true"]')].map((button) => button.textContent.trim()),
    sideBySide: !!block.querySelector('[data-testid="vv-side-by-side"]'),
  };
}

/** Set a native <select> through its prototype setter and fire the change event React listens to. */
function pageSetSelect(selector, value) {
  const el = document.querySelector(selector);
  if (!el) return { ok: false, why: "select not found" };
  if (el.tagName !== "SELECT") return { ok: false, why: `not a select: ${el.tagName}` };
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value")?.set;
  if (!setter) return { ok: false, why: "no native value setter" };
  setter.call(el, value);
  el.dispatchEvent(new Event("change", { bubbles: true }));
  return { ok: true, value: el.value };
}

function pageClickTool(label) {
  const section = document.querySelector("section[aria-label='Import an external screenshot']");
  const button = section
    ? [...section.querySelectorAll("[aria-label='Imported screenshot annotation tools'] button")]
      .find((node) => node.textContent.trim() === label)
    : null;
  if (!button) return false;
  button.click();
  return true;
}

/** Scroll the imported annotation overlay into view and return its viewport rectangle (numbers only). */
function pageOverlayRect() {
  const section = document.querySelector("section[aria-label='Import an external screenshot']");
  const overlay = section ? section.querySelector('[data-testid="ac-overlay"]') : null;
  if (!overlay) return null;
  overlay.scrollIntoView({ block: "center", inline: "center" });
  const rect = overlay.getBoundingClientRect();
  if (!(rect.width > 0) || !(rect.height > 0)) return null;
  return { x: rect.left, y: rect.top, w: rect.width, h: rect.height };
}

function pageClickCompareMode(label) {
  const section = document.querySelector("section[aria-label='Import an external screenshot']");
  const button = section
    ? [...section.querySelectorAll(".vv-compare-modes button")].find((node) => node.textContent.trim() === label)
    : null;
  if (!button) return false;
  button.click();
  return true;
}

function pageOpenCaptureAt(index) {
  const cards = [...document.querySelectorAll(".vv-grid [data-testid='vv-capture-card']")];
  const card = cards[index];
  if (!card) return false;
  card.scrollIntoView({ block: "center" });
  card.click();
  return true;
}

/** The feedback draft of the selected capture: the task picker, the past-feedback baseline and the unsent send. */
function pageDraftState(taskId) {
  const detail = document.querySelector(".vv-detail");
  if (!detail) return null;
  const select = detail.querySelector('select[aria-label="Link to task"]');
  const options = select
    ? [...select.options].map((option) => ({ value: option.value, text: option.textContent.trim() }))
    : [];
  const selected = select ? select.value : null;
  const selectedText = select && select.selectedOptions[0] ? select.selectedOptions[0].textContent.trim() : null;
  const send = [...detail.querySelectorAll("button")]
    .find((button) => button.textContent.trim().startsWith("Send to the principal")) || null;
  return {
    present: true,
    capture: detail.getAttribute("aria-label"),
    options,
    option: options.find((option) => option.value === taskId) || null,
    selected,
    selectedText,
    past: detail.querySelectorAll('section[aria-label="Past feedback"] li').length,
    pastEmpty: !!detail.querySelector('section[aria-label="Past feedback"] p.vv-muted'),
    sendText: send ? send.textContent.trim() : null,
    sendDisabled: send ? !!send.disabled : null,
    sentStatus: !!detail.querySelector(".vv-sent"),
    alert: detail.querySelector("p[role='alert']")?.textContent.trim() ?? null,
  };
}

function pageCaptureCount() {
  return document.querySelectorAll(".vv-grid [data-testid='vv-capture-card']").length;
}

// ------------------------------------------------------------------ file input via CDP DOM
async function setFileOnInput(path) {
  const doc = await send("DOM.getDocument", { depth: -1, pierce: true });
  const root = doc && doc.root ? doc.root.nodeId : 0;
  if (!root) throw new Error("DOM document is unavailable");
  const found = await send("DOM.querySelector", { nodeId: root, selector: FILE_INPUT });
  const nodeId = found && found.nodeId ? found.nodeId : 0;
  if (!nodeId) throw new Error("the imported-screenshot file input was not found");
  await send("DOM.setFileInputFiles", { nodeId, files: [path] });
  return nodeId;
}

const numberOf = (value) => (typeof value === "number" ? value : null);
const optionValues = (state) => (state && Array.isArray(state.compareOptions) ? state.compareOptions : []);

// ------------------------------------------------------------------ main
try {
  if (!portOk) throw new Error(`CDP port must be a loopback port number, got ${JSON.stringify(portArg)}`);
  if (!outDirOk) throw new Error("out dir is required");
  if (!taskOk) throw new Error("task id is required (third argument or DCC_VISUAL_TASK) and must be a token");
  mkdirSync(outAbs, { recursive: true });

  // Fixture: exists, is a PNG by magic, and is within the size the assignment permits.
  try {
    const stat = statSync(fixturePath);
    const head = readFileSync(fixturePath).subarray(0, 8);
    const magicOk = PNG_MAGIC.every((byte, index) => head[index] === byte);
    fixtureBytes = stat.size;
    record("fixture PNG is present", stat.isFile() && magicOk && fixtureBytes > 0,
      `${fixturePath} — ${fixtureBytes} bytes${magicOk ? "" : "; bad magic"}`);
    record("fixture is at most 50 KB", fixtureBytes > 0 && fixtureBytes <= MAX_FIXTURE_BYTES, `${fixtureBytes} bytes`);
    if (!stat.isFile() || !magicOk || fixtureBytes <= 0) throw new Error("the fixture PNG is unusable");
  } catch (err) {
    if (!checks.some((check) => check.name === "fixture PNG is present")) {
      record("fixture PNG is present", false, `${fixturePath}: ${errText(err)}`);
    }
    throw err;
  }

  // The refusal file is written into the out directory (never into the repository).
  writeFileSync(refusalPath, "R8C refusal fixture: this is text, not a PNG or JPEG image.\n", "utf8");
  record("refusal .txt written", statSync(refusalPath).size > 0, refusalPath);

  const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`, {
    signal: AbortSignal.timeout(10000),
  })).json();
  const page = Array.isArray(targets)
    ? targets.find((target) => target.type === "page" && typeof target.webSocketDebuggerUrl === "string")
    : null;
  if (!page) throw new Error("no page target on the CDP endpoint");
  const wsUrl = new URL(page.webSocketDebuggerUrl);
  if (wsUrl.protocol !== "ws:" || !["127.0.0.1", "localhost"].includes(wsUrl.hostname)
      || Number(wsUrl.port) !== port) {
    throw new Error(`refusing CDP target ${page.webSocketDebuggerUrl}: not the loopback port ${port}`);
  }
  ws = new WebSocket(wsUrl.toString());
  await new Promise((resolveFn, rejectFn) => {
    const timer = setTimeout(() => rejectFn(new Error("CDP WebSocket open timed out")), 15000);
    ws.onopen = () => { clearTimeout(timer); resolveFn(); };
    ws.onerror = () => { clearTimeout(timer); rejectFn(new Error("CDP WebSocket failed to open")); };
  });
  ws.onmessage = (message) => {
    const msg = JSON.parse(message.data);
    if (msg.id && send.pending.has(msg.id)) {
      const resolveFn = send.pending.get(msg.id);
      send.pending.delete(msg.id);
      resolveFn(msg);
    }
  };
  await send("Runtime.enable");
  await send("Page.enable");
  record("CDP connected", true, `loopback port ${port}`);

  // 1) Visual feedback view.
  const nav = await evaluate(pageNav, "Visual feedback");
  record("open Visual feedback", nav);
  if (!nav) throw new Error("could not open Visual feedback");
  const view = await waitFor(pageImportState, [], (state) => (state && state.input ? state : null), 60000,
    "import panel");
  record("import panel rendered", !!view.ok && !!view.value && !!view.value.input,
    view.ok ? "Screenshot file input present" : "the import panel did not render");
  if (!view.ok) throw new Error("the Visual feedback import panel did not render (is a project selected?)");

  const capturesBefore = await evaluate(pageCaptureCount);
  const captureCount = numberOf(capturesBefore) ?? 0;

  // 2) D26 refusal first: a .txt must be rejected and must not create an imported record.
  const refusalNode = await setFileOnInput(refusalPath);
  record("refusal file set on the input", refusalNode > 0, refusalPath);
  const refused = await waitFor(pageImportState, [], (state) => (
    state && state.alert && state.alert.includes("Only PNG or JPEG images can be imported.") ? state : null
  ), 30000, "refusal alert");
  const refusedState = refused.ok ? refused.value : null;
  refusal = refusedState;
  record("refusal shows the rejection text", !!refusedState && refusedState.alert === WRONG_TYPE,
    refusedState ? refusedState.alert : "the component's refusal text did not appear within 30000 ms");
  const afterRefusal = refusedState || (await evaluate(pageImportState));
  const capturesAfterRefusal = numberOf(await evaluate(pageCaptureCount)) ?? captureCount;
  record("refusal created no record", !!afterRefusal && !afterRefusal.imported && !afterRefusal.canvas
      && afterRefusal.annotations.length === 0 && capturesAfterRefusal === captureCount,
  afterRefusal
    ? `imported=${JSON.stringify(afterRefusal.imported)} canvas=${afterRefusal.canvas} annotations=${afterRefusal.annotations.length} captures=${capturesAfterRefusal}`
    : "the import panel is no longer readable");
  await shot("visual-refusal.png");

  // 3) Legitimate path: import the fixture PNG.
  const importNode = await setFileOnInput(fixturePath);
  record("fixture set on the input", importNode > 0, fixturePath);
  const importedState = await waitFor(pageImportState, [], (state) => {
    const line = state && state.imported ? state.imported : "";
    return /^Imported: .+ · \d+ × \d+ px · (PNG|JPEG) · local only$/.test(line) ? state : null;
  }, 30000, "import accepted");
  const accepted = importedState.ok ? importedState.value : null;
  record("fixture imported", !!accepted, accepted ? accepted.imported : "no imported line appeared within 30000 ms");
  if (!accepted) throw new Error("the fixture PNG was not accepted by the import panel");
  imported = accepted;
  record("import has no error", !accepted.alert, accepted.alert || "no alert");
  record("imported image is a local blob URL",
    !!accepted.image && accepted.image.alt === "Imported screenshot (annotation base)"
      && typeof accepted.image.src === "string" && accepted.image.src.startsWith("blob:"),
    accepted.image ? `${accepted.image.alt} src=${String(accepted.image.src).slice(0, 80)}` : "no imported image element");
  await shot("visual-imported.png");

  // 4) One rectangle with real pointer input on the annotation canvas.
  record("Box tool clicked", await evaluate(pageClickTool, "Box"));
  const boxTool = await waitFor(pageImportState, [], (state) => (state && state.boxPressed === "true" ? state : null),
    10000, "box tool active");
  record("Box tool active", boxTool.ok, boxTool.ok ? "aria-pressed=true" : "the Box button is not pressed");
  const rect = await evaluate(pageOverlayRect);
  if (!rect || !(rect.w > 0) || !(rect.h > 0)) throw new Error("the annotation canvas has no visible rectangle");
  await sleep(400);
  const from = { x: rect.x + rect.w * 0.12, y: rect.y + rect.h * 0.22 };
  const to = { x: rect.x + rect.w * 0.45, y: rect.y + rect.h * 0.52 };
  await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: from.x, y: from.y });
  await send("Input.dispatchMouseEvent", {
    type: "mousePressed", x: from.x, y: from.y, button: "left", buttons: 1, clickCount: 1,
  });
  for (let i = 1; i <= 8; i++) {
    const point = { x: from.x + (to.x - from.x) * i / 8, y: from.y + (to.y - from.y) * i / 8 };
    await send("Input.dispatchMouseEvent", { type: "mouseMoved", x: point.x, y: point.y, button: "left", buttons: 1 });
    await sleep(30);
  }
  await send("Input.dispatchMouseEvent", {
    type: "mouseReleased", x: to.x, y: to.y, button: "left", buttons: 0, clickCount: 1,
  });
  const annotated = await waitFor(pageImportState, [], (state) => (
    state && state.annotations.length >= 1 && state.annotations.some((a) => a.kind === "box") ? state : null
  ), 10000, "box annotation");
  record("one box annotation drawn", annotated.ok,
    annotated.ok ? JSON.stringify(annotated.value.annotations) : "no box annotation appeared within 10000 ms");
  if (!annotated.ok) throw new Error("the rectangle was not added to the annotation list");
  await shot("visual-annotated.png");

  // 5) Before/after with an existing server capture (import panel comparison).
  const importState = annotated.value;
  record("comparison select present", importState.compareOptions.some((option) => option.value === ""),
    "Compare imported screenshot with capture");
  const captureOptions = optionValues(importState).filter((option) => option.value !== "");
  record("an existing capture is available", captureOptions.length > 0,
    `${captureOptions.length} capture option(s)`);
  if (captureOptions.length > 0) {
    const compareTo = captureOptions[0].value;
    compareCapture = compareTo;
    const setCompare = await evaluate(pageSetSelect, COMPARE_SELECT, compareTo);
    record("comparison capture selected", setCompare.ok && setCompare.value === compareTo,
      setCompare.ok ? compareTo : setCompare.why);
    const compared = await waitFor(pageCompareState, [], (state) => (
      state && state.present && Array.isArray(state.alts)
        && state.alts.includes(`Capture ${compareTo}`) && state.alts.includes("Imported screenshot") ? state : null
    ), 30000, "before/after block");
    comparison = compared.ok ? compared.value : null;
    record("before/after block shows both images", !!comparison,
      comparison ? JSON.stringify(comparison.alts) : "the comparison block did not render both images within 30000 ms");
    record("before/after slider is at 50", !!comparison && comparison.split === "50" && comparison.ariaNow === "50",
      comparison ? `value=${comparison.split} aria-valuenow=${comparison.ariaNow}` : "no slider");
    if (comparison) {
      record("side-by-side mode available", await evaluate(pageClickCompareMode, "Side by side"));
      const side = await waitFor(pageCompareState, [], (state) => (
        state && state.present && state.sideBySide && state.alts.length >= 2 ? state : null
      ), 10000, "side-by-side");
      record("side-by-side shows both images", side.ok, side.ok ? JSON.stringify(side.value.alts) : "not shown");
      if (side.ok) {
        await evaluate(pageClickCompareMode, "Slider");
        const back = await waitFor(pageCompareState, [], (state) => (
          state && state.present && !state.sideBySide && state.split === "50" ? state : null
        ), 10000, "slider mode");
        record("slider mode restored", back.ok, back.ok ? "slider at 50" : "slider mode did not return");
        if (back.ok) comparison = back.value;
      }
    }
    await shot("visual-compare.png");

    // 6) Task link on the same capture's feedback draft (the only task-link UI in the view).
    const cardIndex = optionValues(importState).filter((option) => option.value !== "")
      .findIndex((option) => option.value === compareTo);
    record("capture opened in the gallery", await evaluate(pageOpenCaptureAt, cardIndex), `card index ${cardIndex}`);
    const detail = await waitFor(pageDraftState, [targetTask], (state) => (
      state && state.present && state.capture === `Capture ${compareTo}` ? state : null
    ), 20000, "capture detail");
    const draft = detail.ok ? detail.value : null;
    record("capture feedback draft is open", !!draft, draft ? draft.capture : "capture detail did not render");
    if (!draft) throw new Error("the capture detail did not render");
    record("task is offered by the snapshot", !!draft.option,
      draft.option ? `${draft.option.value} (${draft.option.text})` : `available: ${draft.options.map((o) => o.value).join(",")}`);
    if (!draft.option) throw new Error(`task ${targetTask} is not in the snapshot's task list`);
    const beforePast = draft.past;
    const setTask = await evaluate(pageSetSelect, TASK_SELECT, targetTask);
    record("task link selected", setTask.ok && setTask.value === targetTask,
      setTask.ok ? targetTask : setTask.why);
    const linked = await waitFor(pageDraftState, [targetTask], (state) => (
      state && state.selected === targetTask && state.selectedText === targetTask ? state : null
    ), 10000, "task link shown");
    taskLink = linked.ok ? linked.value : null;
    record("draft record shows the task link", !!taskLink && taskLink.selected === targetTask
        && taskLink.selectedText === targetTask,
    taskLink
      ? `Link to task = ${taskLink.selected} (${taskLink.selectedText})`
      : "the task picker did not show the linked task within 10000 ms");
    record("draft was not sent", !!taskLink && !taskLink.sentStatus
        && taskLink.past === beforePast && typeof taskLink.sendText === "string"
        && taskLink.sendText.startsWith("Send to the principal"),
    taskLink
      ? `past feedback ${beforePast} → ${taskLink.past}; send control "${taskLink.sendText}" (not clicked)`
      : "draft unreadable");
    record("no capture draft error", !!taskLink && !taskLink.alert, taskLink?.alert || "no alert");
    await shot("visual-linked.png");
  } else {
    record("before/after block shows both images", false, "no existing capture to compare with");
    record("draft record shows the task link", false, "not reached: the task link lives on a server capture");
    await shot("visual-compare.png");
    await shot("visual-linked.png");
  }
} catch (err) {
  record("driver run", false, errText(err));
}

// Summary fields for the report/principal; they never change the exit decision.
const result = {
  nonce,
  ok: checks.length > 0 && checks.every((check) => check.ok),
  task_id: taskOk ? targetTask : null,
  fixture: { path: fixturePath, bytes: fixtureBytes },
  refusal: refusal ? { alert: refusal.alert, imported: refusal.imported, canvas: refusal.canvas } : null,
  imported,
  comparison: comparison
    ? { capture: compareCapture, alts: comparison.alts, split: comparison.split }
    : null,
  task_link: taskLink
    ? { capture: taskLink.capture, task: taskLink.selected, shown: taskLink.selectedText, past: taskLink.past }
    : null,
  draft: {
    mode: "left-unsent",
    imported_annotations: imported ? imported.annotations.length : 0,
    note: "No send/submit control was clicked; the desktop closes on wrapper exit, discarding in-memory drafts.",
  },
  checks,
  screenshots,
};
try { ws?.close(); } catch { /* already closed */ }
console.log(JSON.stringify(result));
process.exit(result.ok ? 0 : 1);
