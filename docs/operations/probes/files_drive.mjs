// R9B (WS5): qualification driver for file and worktree inspection in the REAL desktop build.
// Usage: node files_drive.mjs <cdp-port> <out-dir> <task-id>
//
// The driver reaches everything through the desktop UI over the loopback CDP port: it opens Runs & review, selects the
// most recent run of <task-id>, opens that run's Files tab and then
//   1. reads the committed directory listing (non-empty, or a stated empty/truncated state),
//   2. opens a file and checks that its content renders as plain text through the FileBrowser line structure,
//   3. picks a file changed by the task (from the Changes tab, else a file whose After and Before differ), shows
//      After then Before through the Reference toggle, checks the content differs (or the exact "not present before
//      this task" text), and opens the Changes tab diff for it.
//
// Refusal (D26): the Files browser has no free-text path input (verified against review/FileBrowser.tsx and here at
// run time). The driver asserts that neither the Files panel nor the active run inspector contains an input/textarea,
// records "no path input exists", and checks that the breadcrumb root is the repository root (no crumb above it).
//
// Read-only: the driver never clicks approve/merge/reject/send and never navigates the app itself. The only URLs it
// opens are the CDP loopback endpoint. The task id is validated before any connection is made.
//
// Selectors come from apps/desktop/src/App.tsx (nav "Runs & review", ul.run-list), views/RunInspector.tsx
// (role=tab data-tab='files'/'changes', section#ri-panel-files, section#ri-panel-changes, dl.ri-facts),
// review/FileBrowser.tsx ([role=group][aria-label="Reference"], nav[aria-label="Breadcrumb"],
// [aria-label="Directory listing"], .fb-entry/.fb-dir/.fb-file, .fb-line, [role=group][aria-label="File content: …"],
// .fb-state) and review/DiffView.tsx (section.dv-section[aria-label="Changes for …"], .dv-row, .dv-hunk).
//
// The result is a single JSON object printed last; exit code 0 only when every check passed.
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { randomUUID } from "node:crypto";

const [portArg, outDir, taskArg] = process.argv.slice(2);
const nonce = `r9b-${randomUUID()}`;
const checks = [];
const screenshots = [];

// The scheduler's task-id shape (see the assignment); e.g. R9B, R8A.
const TASK_ID_RE = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;
const taskId = typeof taskArg === "string" ? taskArg.trim() : "";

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
const taskOk = TASK_ID_RE.test(taskId);

let ws = null;
let targetRunId = null;
let changedFile = null;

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

function pageRunIds() {
  const list = document.querySelector("ul[aria-label='Runs']") || document.querySelector("ul.run-list");
  if (!list) return null;
  return [...list.querySelectorAll("button .run-id")].map((node) => node.textContent.trim());
}

function pageClickRun(runId) {
  const list = document.querySelector("ul[aria-label='Runs']") || document.querySelector("ul.run-list");
  if (!list) return false;
  const button = [...list.querySelectorAll("button")]
    .find((node) => (node.querySelector(".run-id")?.textContent || "").trim() === runId);
  if (!button) return false;
  button.click();
  return true;
}

function pageSelectedRun() {
  const node = document.querySelector("ul.run-list button[aria-current='true'] .run-id, ul[aria-label='Runs'] button[aria-current='true'] .run-id");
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

function pageOpenTab(id) {
  const tab = document.querySelector(`.run-inspector button[role='tab'][data-tab='${id}']`);
  if (!tab) return { ok: false, why: `no ${id} tab` };
  const already = tab.getAttribute("aria-selected") === "true";
  if (!already) tab.click();
  return { ok: true, already };
}

function pageTabExists(id) {
  return !!document.querySelector(`.run-inspector button[role='tab'][data-tab='${id}']`);
}

function pagePanelState() {
  const panel = document.getElementById("ri-panel-files");
  if (!panel) return { present: false };
  const listing = panel.querySelector("[aria-label='Directory listing']");
  const statusTexts = listing
    ? [...listing.querySelectorAll("[role='status']")].map((node) => node.textContent.trim())
    : [];
  const loading = statusTexts.some((text) => /Loading files/i.test(text));
  const entries = [...panel.querySelectorAll(".fb-entry")].map((el) => ({
    name: (el.querySelector(".fb-name")?.textContent || "").trim(),
    type: el.classList.contains("fb-dir") ? "dir" : "file",
    current: el.getAttribute("aria-current"),
  }));
  const emptyText = (listing?.querySelector(".fb-empty")?.textContent || "").trim() || null;
  const missingText = (listing?.querySelector(".fb-state")?.textContent || "").trim() || null;
  const truncated = [...panel.querySelectorAll(".fb-truncated")]
    .some((node) => /listing truncated/i.test(node.textContent));
  const refLabel = (panel.querySelector(".fb-ref-label")?.textContent || "").trim() || null;
  const refName = (panel.querySelector(".fb-ref-name")?.textContent || "").trim() || null;
  const refButtons = [...panel.querySelectorAll("[role='group'][aria-label='Reference'] button")].map((node) => ({
    text: node.textContent.trim(),
    pressed: node.getAttribute("aria-pressed") === "true",
  }));
  const nav = panel.querySelector("nav[aria-label='Breadcrumb']");
  const crumbButtons = nav ? [...nav.querySelectorAll("button.fb-crumb")] : [];
  const crumbs = crumbButtons.map((node) => ({
    text: node.textContent.trim(),
    current: node.getAttribute("aria-current"),
  }));
  const rootCurrent = !!crumbButtons[0] && crumbButtons[0].getAttribute("aria-current") === "page";
  const viewer = panel.querySelector(".fb-viewer");
  const fileMeta = (panel.querySelector(".fb-file-meta")?.textContent || "").trim() || null;
  const filePath = (panel.querySelector(".fb-file-path")?.textContent || "").trim() || null;
  const viewerState = (viewer?.querySelector(".fb-state")?.textContent || "").trim() || null;
  const viewerEmpty = (viewer?.querySelector(".fb-empty")?.textContent || "").trim() || null;
  const binary = (panel.querySelector(".fb-binary")?.textContent || "").trim() || null;
  const viewerAlert = (viewer?.querySelector("[role='alert']")?.textContent || "").trim() || null;
  const fileStatus = viewer ? [...viewer.querySelectorAll("[role='status']")] : [];
  const fileLoading = fileStatus.some((node) => /Loading file/i.test(node.textContent));
  const panelInputs = [...panel.querySelectorAll("input, textarea")].map((el) => ({
    tag: el.tagName,
    type: el.getAttribute("type"),
    aria: el.getAttribute("aria-label"),
    placeholder: el.getAttribute("placeholder"),
  }));
  const inspectorInputs = [...document.querySelectorAll(".run-inspector input, .run-inspector textarea")].map((el) => ({
    tag: el.tagName,
    type: el.getAttribute("type"),
    aria: el.getAttribute("aria-label"),
    placeholder: el.getAttribute("placeholder"),
  }));
  return {
    present: true,
    treeReady: !loading && !!listing
      && (entries.length > 0 || emptyText !== null || truncated || missingText !== null),
    loading,
    entries,
    emptyText,
    missingText,
    truncated,
    alerts: [...panel.querySelectorAll("[role='alert']")].map((node) => node.textContent.trim()),
    note: (panel.querySelector(".fb-note")?.textContent || "").trim() || null,
    refLabel,
    refName,
    refButtons,
    crumbs,
    path: crumbButtons.map((node) => node.textContent.trim()).slice(1).join("/"),
    rootCurrent,
    fileLoading,
    fileMeta,
    filePath,
    viewerState,
    viewerEmpty,
    binary,
    viewerAlert,
    panelInputs,
    inspectorInputs,
    panelInputCount: panelInputs.length,
    inspectorInputCount: inspectorInputs.length,
  };
}

function pageBreadcrumbState() {
  const nav = document.querySelector("#ri-panel-files nav[aria-label='Breadcrumb']");
  if (!nav) return null;
  const buttons = [...nav.querySelectorAll("button.fb-crumb")];
  const texts = buttons.map((node) => node.textContent.trim());
  const current = buttons.find((node) => node.getAttribute("aria-current") === "page");
  return {
    crumbs: texts,
    path: texts.slice(1).join("/"),
    current: current ? current.textContent.trim() : null,
    rootCurrent: !!buttons[0] && buttons[0].getAttribute("aria-current") === "page",
  };
}

function pageClickCrumbRoot() {
  const nav = document.querySelector("#ri-panel-files nav[aria-label='Breadcrumb']");
  const button = nav ? nav.querySelector("button.fb-crumb") : null;
  if (!button) return { ok: false, why: "no breadcrumb root button" };
  const already = button.getAttribute("aria-current") === "page";
  if (!already) button.click();
  return { ok: true, already };
}

function pageClickEntry(name, type) {
  const panel = document.getElementById("ri-panel-files");
  if (!panel) return { ok: false, why: "the Files panel is not present" };
  const match = [...panel.querySelectorAll(".fb-entry")].find((el) => {
    const label = (el.querySelector(".fb-name")?.textContent || "").trim();
    const kind = el.classList.contains("fb-dir") ? "dir" : "file";
    return label === name && kind === type;
  });
  if (!match) return { ok: false, why: `${type} ${name} is not listed` };
  match.scrollIntoView({ block: "nearest" });
  match.click();
  return { ok: true };
}

function pageClickRef(text) {
  const group = document.querySelector("#ri-panel-files [role='group'][aria-label='Reference']");
  if (!group) return { ok: false, why: "the Reference toggle is not present" };
  const button = [...group.querySelectorAll("button")].find((node) => node.textContent.trim() === text);
  if (!button) return { ok: false, why: `no ${text} button` };
  if (button.getAttribute("aria-pressed") === "true") return { ok: true, already: true };
  button.click();
  return { ok: true, already: false };
}

function pageFileState() {
  const panel = document.getElementById("ri-panel-files");
  if (!panel) return { present: false };
  const group = panel.querySelector("[role='group'][aria-label^='File content: ']");
  const pressed = [...panel.querySelectorAll("[role='group'][aria-label='Reference'] button")]
    .find((node) => node.getAttribute("aria-pressed") === "true");
  const viewer = panel.querySelector(".fb-viewer");
  const status = viewer ? [...viewer.querySelectorAll("[role='status']")] : [];
  let rows = [];
  let badRows = 0;
  let extraElements = 0;
  let texts = [];
  let lineNumbers = [];
  if (group) {
    rows = [...group.children];
    const allowed = new Set();
    for (const row of rows) {
      allowed.add(row);
      for (const child of row.children) allowed.add(child);
      const kids = [...row.children];
      const okRow = row.tagName === "DIV" && row.classList.contains("fb-line")
        && kids.length === 2
        && kids[0].tagName === "SPAN" && kids[0].classList.contains("fb-line-no")
        && kids[1].tagName === "SPAN" && kids[1].classList.contains("fb-line-text");
      if (!okRow) badRows += 1;
    }
    extraElements = [...group.querySelectorAll("*")].filter((node) => !allowed.has(node)).length;
    texts = [...group.querySelectorAll(".fb-line-text")].map((node) => node.textContent);
    lineNumbers = [...group.querySelectorAll(".fb-line-no")].map((node) => node.textContent.trim());
  }
  return {
    present: true,
    ref: pressed ? pressed.textContent.trim() : null,
    refLabel: (panel.querySelector(".fb-ref-label")?.textContent || "").trim() || null,
    refName: (panel.querySelector(".fb-ref-name")?.textContent || "").trim() || null,
    fileMeta: (panel.querySelector(".fb-file-meta")?.textContent || "").trim() || null,
    filePath: (panel.querySelector(".fb-file-path")?.textContent || "").trim() || null,
    group: !!group,
    label: group ? group.getAttribute("aria-label") : null,
    rows: rows.length,
    lineCount: group ? group.querySelectorAll(".fb-line").length : 0,
    badRows,
    extraElements,
    texts,
    lineNumbers,
    text: group ? group.textContent : null,
    binary: (panel.querySelector(".fb-binary")?.textContent || "").trim() || null,
    viewerState: (viewer?.querySelector(".fb-state")?.textContent || "").trim() || null,
    viewerEmpty: (viewer?.querySelector(".fb-empty")?.textContent || "").trim() || null,
    alert: (viewer?.querySelector("[role='alert']")?.textContent || "").trim() || null,
    loading: status.some((node) => /Loading file/i.test(node.textContent)),
  };
}

function pageChangedFiles() {
  const panel = document.getElementById("ri-panel-changes");
  if (!panel) return { present: false };
  const loading = !!panel.querySelector(".dv-loading");
  const error = (panel.querySelector("[role='alert']")?.textContent || "").trim() || null;
  const state = (panel.querySelector(".dv-state")?.textContent || "").trim() || null;
  const listPaths = [...panel.querySelectorAll(".dv-file-list .dv-path")].map((node) => node.textContent.trim());
  const sectionPaths = [...panel.querySelectorAll("section.dv-section")]
    .map((node) => node.getAttribute("aria-label") || "")
    .filter((label) => label.startsWith("Changes for "))
    .map((label) => label.slice("Changes for ".length));
  const integrated = (panel.querySelector(".dv-integrated")?.textContent || "").trim() || null;
  return {
    present: true,
    loading,
    error,
    state,
    listPaths,
    sectionPaths,
    paths: [...new Set([...listPaths, ...sectionPaths])],
    integrated,
  };
}

function pageScrollToChange(paths) {
  const panel = document.getElementById("ri-panel-changes");
  if (!panel) return { ok: false, why: "the Changes panel is not present" };
  const wanted = Array.isArray(paths) ? paths : [paths];
  const exactLabels = new Set(wanted.map((path) => `Changes for ${path}`));
  const sections = [...panel.querySelectorAll("section.dv-section")];
  let section = sections.find((node) => exactLabels.has(node.getAttribute("aria-label")));
  if (!section) {
    section = sections.find((node) => wanted.some((path) => (node.getAttribute("aria-label") || "").includes(path)));
  }
  if (!section) return { ok: false, why: `no diff section for ${wanted.join(" / ")}`, sections: sections.map((n) => n.getAttribute("aria-label")) };
  section.scrollIntoView({ block: "start" });
  return {
    ok: true,
    label: section.getAttribute("aria-label"),
    lines: section.querySelectorAll(".dv-row").length,
    hunks: section.querySelectorAll(".dv-hunk").length,
    note: (section.querySelector(".dv-file-empty, .dv-binary, .dv-muted")?.textContent || "").trim() || null,
  };
}

// ------------------------------------------------------------------ driver-side helpers
const REF_LABEL = { branch: /^task branch$/i, base: /^base, before this task$/i };

/** Wait for a settled file view on the requested ref (the file meta must name the same ref the tree shows). */
const waitFileView = (ref, expectedPath) => waitFor(pageFileState, [], (state) => {
  if (!state || state.present === false || state.loading) return null;
  if (!state.refLabel || !REF_LABEL[ref].test(state.refLabel)) return null;
  if (state.alert || state.viewerState) return state;
  if (state.filePath !== expectedPath) return null;
  const sameRefName = !!state.refName && !!state.fileMeta && state.fileMeta.startsWith(`${state.refName} ·`);
  if ((state.group || state.binary || state.viewerEmpty) && sameRefName) return state;
  return null;
}, 25000, `file view (${ref})`);

/**
 * Wait for the listing at one breadcrumb path. Two consecutive matching reads are required, so a render where the
 * breadcrumb has advanced but the previous listing is still on screen never counts as the new directory.
 */
async function waitListingAt(expected, label = `listing at ${expected || "root"}`, timeoutMs = 45000) {
  const deadline = Date.now() + timeoutMs;
  let last;
  while (Date.now() < deadline) {
    const first = await evaluate(pagePanelState);
    last = first;
    if (first && first.present && !first.loading && first.treeReady && first.path === expected) {
      await sleep(250);
      const second = await evaluate(pagePanelState);
      last = second;
      if (second && second.present && !second.loading && second.treeReady && second.path === expected
          && JSON.stringify(second.entries) === JSON.stringify(first.entries)) {
        return { ok: true, value: second, last: second };
      }
    }
    await sleep(200);
  }
  return { ok: false, value: null, last };
}

const waitChanges = (label = "Changes tab") => waitFor(pageChangedFiles, [],
  (state) => (state && state.present && !state.loading ? state : null), 45000, label);

/** Navigate to a directory from the breadcrumb root, clicking each segment. */
async function goToDir(dirs) {
  const root = await evaluate(pageClickCrumbRoot);
  if (!root.ok) return { ok: false, why: root.why };
  let listing = await waitListingAt("", "root listing");
  if (!listing.ok) {
    return { ok: false, why: `the root listing did not load: ${(listing.last?.alerts || []).join("; ") || "no listing"}` };
  }
  for (let index = 0; index < dirs.length; index += 1) {
    const name = dirs[index];
    const expected = dirs.slice(0, index + 1).join("/");
    if (!listing.value.entries.some((entry) => entry.name === name && entry.type === "dir")) {
      return { ok: false, why: `directory ${name} is not listed at ${dirs.slice(0, index).join("/") || "root"}` };
    }
    const click = await evaluate(pageClickEntry, name, "dir");
    if (!click.ok) return { ok: false, why: click.why };
    const at = await waitFor(pageBreadcrumbState, [], (state) => (state && state.path === expected ? state : null),
      20000, `breadcrumb at ${expected}`);
    if (!at.ok) return { ok: false, why: `the breadcrumb did not reach ${expected}` };
    listing = await waitListingAt(expected, `listing at ${expected}`);
    if (!listing.ok) {
      return { ok: false, why: `the listing at ${expected} did not load: ${(listing.last?.alerts || []).join("; ") || "no listing"}` };
    }
  }
  return { ok: true, state: listing.value, path: dirs.join("/") };
}

/** Navigate to a file path and wait for its After view to settle. */
async function openFilePath(path) {
  const segments = path.split("/").filter(Boolean);
  if (segments.length === 0) return { ok: false, why: "empty path" };
  const name = segments[segments.length - 1];
  const dirs = segments.slice(0, -1);
  // Always start from After, even after a previous comparison left the Browser on Before.
  const reset = await evaluate(pageClickRef, "After");
  if (!reset.ok) return { ok: false, why: reset.why };
  const nav = await goToDir(dirs);
  if (!nav.ok) return nav;
  if (!nav.state.entries.some((entry) => entry.name === name && entry.type === "file")) {
    return { ok: false, why: `file ${name} is not listed in ${dirs.join("/") || "root"}` };
  }
  const click = await evaluate(pageClickEntry, name, "file");
  if (!click.ok) return { ok: false, why: click.why };
  const view = await waitFileView("branch", path);
  return { ok: true, settled: view.ok, file: view.ok ? view.value : view.last };
}

const prefer = (path) => {
  const base = path.split("/").pop() || "";
  if (/^README(\.[A-Za-z0-9]+)?$/i.test(base)) return 0;
  if (/^AGENTS\.md$/i.test(base)) return 1;
  if (/\.(md|txt|py|ts|tsx|js|mjs|cjs|json|toml|ya?ml|css|html|rs|sh|ps1|bat|cfg|ini)$/i.test(base)) return 2;
  return 3;
};

/** Breadth-first search for a file that renders as text; returns the first usable path and its After view. */
async function findTextFile() {
  const queue = [""];
  const seen = new Set();
  let visited = 0;
  let attempts = 0;
  while (queue.length > 0 && visited < 10 && attempts < 10) {
    const dir = queue.shift();
    if (seen.has(dir)) continue;
    seen.add(dir);
    visited += 1;
    const nav = await goToDir(dir.split("/").filter(Boolean));
    if (!nav.ok) continue;
    const entries = nav.state.entries || [];
    const depth = dir === "" ? 0 : dir.split("/").length;
    if (depth < 2) {
      for (const entry of entries) {
        if (entry.type === "dir" && !entry.name.startsWith(".")) queue.push(dir ? `${dir}/${entry.name}` : entry.name);
      }
    }
    const files = entries.filter((entry) => entry.type === "file")
      .map((entry) => (dir ? `${dir}/${entry.name}` : entry.name))
      .sort((a, b) => prefer(a) - prefer(b) || a.localeCompare(b));
    for (const path of files.slice(0, 8)) {
      attempts += 1;
      const opened = await openFilePath(path);
      if (!opened.ok || !opened.settled) continue;
      const state = opened.file;
      if (state && state.group && state.lineCount >= 1 && state.badRows === 0 && state.extraElements === 0) {
        return { ok: true, path, state };
      }
    }
  }
  return { ok: false, why: "no listed text file rendered a File content group" };
}

/** Git renders renames as "old => new" (or "dir/{old => new}.ts"); use the After side for navigation. */
const normalizeDiffPath = (path) => {
  if (typeof path !== "string") return path;
  let out = path.trim().replace(/^"|"$/g, "");
  if (out.includes(" => ")) {
    if (out.includes("{") && out.includes("}")) out = out.replace(/\{([^{}]*) => ([^{}]*)\}/, "$2");
    else out = out.split(" => ").pop();
  }
  return out.trim();
};

/** Show After then Before for one path; accept text difference or the exact "not present before this task". */
async function compareRefs(path) {
  const opened = await openFilePath(path);
  if (!opened.ok) return { ok: false, why: opened.why };
  if (!opened.settled) return { ok: false, why: "the After file view did not settle" };
  const after = opened.file;
  if (!after || after.alert) return { ok: false, why: after?.alert || "the After file view failed" };
  if (after.binary) return { ok: false, why: "the After view is binary" };
  if (after.viewerState) return { ok: false, why: after.viewerState };
  if (after.viewerEmpty) return { ok: false, why: after.viewerEmpty };
  if (!after.group || after.lineCount < 1) return { ok: false, why: "the After view has no text content" };
  if (after.badRows !== 0 || after.extraElements !== 0) {
    return { ok: false, why: `the After content group has ${after.badRows} bad row(s) and ${after.extraElements} extra element(s)` };
  }
  const toggle = await evaluate(pageClickRef, "Before");
  if (!toggle.ok) return { ok: false, why: toggle.why };
  const view = await waitFileView("base", path);
  const before = view.ok ? view.value : view.last;
  if (!before || before.present === false) return { ok: false, why: "the Before file view did not render" };
  const notPresent = /^not present before this task$/i.test(before.viewerState || "");
  if (!notPresent && before.binary) return { ok: false, why: "the Before view is binary" };
  if (!notPresent && !before.group) {
    return { ok: false, why: before.viewerState || before.viewerEmpty || before.alert || "the Before view has no text content" };
  }
  const afterText = after.texts.join("\n");
  const beforeText = before.group ? before.texts.join("\n") : null;
  const differs = beforeText !== null && afterText !== beforeText;
  if (!notPresent && !differs) return { ok: false, why: "the Before content is identical to After" };
  return { ok: true, after, before, notPresent, differs, beforeText };
}

// ------------------------------------------------------------------ main
try {
  record("task id accepted", taskOk,
    taskOk ? taskId : `refusing ${JSON.stringify(taskArg ?? "")}: expected ${TASK_ID_RE}`);
  if (!portOk) record("CDP port accepted", false, `got ${JSON.stringify(portArg)}`);
  if (!outDirOk) record("out dir accepted", false, "an output directory is required");
  if (!taskOk || !portOk || !outDirOk) throw new Error("invalid arguments; refusing to connect");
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
    // 1) Runs & review: select the most recent run of this task. The list is newest first (App.tsx reverses it),
    //    and only a run with a task id has a Files tab (RunInspector.tsx:274).
    const navReady = await waitFor(pageNavReady, [], (value) => (value === true ? true : null), 60000, "app nav");
    if (!navReady.ok) throw new Error("the app nav did not render");
    if (!record("open Runs & review", await evaluate(pageNav, "Runs & review"))) {
      throw new Error("could not open Runs & review");
    }
    const runList = await waitFor(pageRunIds, [], (value) => (Array.isArray(value) ? value : null),
      45000, "run list");
    if (!runList.ok) throw new Error("the Runs & review list did not render");
    const runIds = runList.value.slice(0, 200);
    record("run list readable", true, `${runIds.length} run(s)`);
    if (runIds.length === 0) {
      record("most recent run of the task", false, "no runs are recorded; there is no run for this task");
      throw new Error("no runs are recorded; there is no run for this task");
    }

    for (const runId of runIds) {
      if (!(await evaluate(pageClickRun, runId))) continue;
      const selected = await waitFor(pageSelectedRun, [], (value) => (value === runId ? value : null),
        8000, `run ${runId} selected`);
      if (!selected.ok) continue;
      const facts = await waitFor(pageInspectorFacts, [], (value) => (value && value.runId === runId ? value : null),
        8000, `facts of run ${runId}`);
      if (!facts.ok) continue;
      const task = (facts.value.task || "").trim();
      if (task !== taskId) continue;
      targetRunId = runId;
      break;
    }
    if (!targetRunId) {
      record("most recent run of the task", false, `no run in the list reports task ${taskId}`);
      throw new Error(`no run in the list reports task ${taskId}`);
    }
    record("most recent run of the task", true, `${taskId} via run ${targetRunId}`);

    const filesTabReady = await waitFor(pageTabExists, ["files"], (exists) => (exists === true ? true : null),
      60000, "Files tab");
    if (!filesTabReady.ok) throw new Error("the selected run has no Files tab; the tab renders after its events load");
    const filesTab = await evaluate(pageOpenTab, "files");
    record("Files tab opened", filesTab.ok, filesTab.ok ? (filesTab.already ? "already selected" : "clicked") : filesTab.why);
    if (!filesTab.ok) throw new Error(filesTab.why);
    const panel = await waitListingAt("", "Files panel");
    if (!panel.ok) {
      throw new Error(`the Files panel did not load: ${(panel.last?.alerts || []).join("; ") || "no listing"}`);
    }
    const tree = panel.value;
    const listingOk = tree.entries.length > 0 || tree.emptyText !== null || tree.truncated;
    const treeEvidence = tree.entries.length > 0
      ? `${tree.entries.length} entr${tree.entries.length === 1 ? "y" : "ies"}: ${tree.entries.slice(0, 6).map((e) => `${e.name}${e.type === "dir" ? "/" : ""}`).join(", ")}${tree.truncated ? " (listing truncated)" : ""}`
      : tree.emptyText ? "stated empty directory" : tree.truncated ? "listing truncated" : tree.missingText || "listing rendered";
    record("directory listing non-empty or a stated empty/truncated state", listingOk, treeEvidence);
    await shot("files-tree.png");

    // 2) D26 refusal: there is no free-text path input in the Files browser, and the breadcrumb root is the root.
    const noInputs = tree.panelInputCount === 0 && tree.inspectorInputCount === 0;
    record("refusal: no path input exists", noInputs,
      noInputs
        ? "no path input exists: 0 input/textarea in #ri-panel-files and 0 in the active run inspector; the tree is navigated only by buttons"
        : `panel inputs ${tree.panelInputCount}, inspector inputs ${tree.inspectorInputCount}`);
    const rootClick = await evaluate(pageClickCrumbRoot);
    if (!rootClick.ok) throw new Error(rootClick.why);
    const rootListing = await waitListingAt("", "root listing");
    if (!rootListing.ok) throw new Error("the breadcrumb root listing did not load");
    const crumb = await evaluate(pageBreadcrumbState);
    const rootOnly = !!crumb && crumb.path === "" && crumb.rootCurrent === true
      && crumb.crumbs.length === 1 && crumb.crumbs[0] === "root"
      && !crumb.crumbs.some((label) => label.includes("..") || /^[A-Za-z]:/.test(label) || /windows/i.test(label));
    record("breadcrumb root never shows a path above the repository root", rootOnly,
      crumb ? `crumbs: ${crumb.crumbs.join(" / ") || "(none)"}; root current: ${crumb.rootCurrent}; path: ${JSON.stringify(crumb.path)}` : "no breadcrumb");

    // 3) Open a file and check its content renders as plain text through the FileBrowser line structure.
    const textFile = await findTextFile();
    if (!textFile.ok) {
      record("file content is plain text", false, textFile.why);
      throw new Error(textFile.why);
    }
    const firstView = textFile.state;
    const lineNumbers = firstView.lineNumbers;
    const sequential = lineNumbers.length === firstView.lineCount
      && lineNumbers.every((value, index) => value === String(index + 1));
    record("file content is plain text", firstView.group && firstView.lineCount >= 1
      && firstView.badRows === 0 && firstView.extraElements === 0 && sequential,
    `${textFile.path}: ${firstView.lineCount} line row(s), ${firstView.badRows} bad row(s), ${firstView.extraElements} extra element(s), line numbers 1..${lineNumbers.length}${sequential ? "" : " (not sequential)"}, label ${JSON.stringify(firstView.label)}`);
    record("file content label names the path", firstView.label === `File content: ${textFile.path}`,
      `label ${JSON.stringify(firstView.label)} for ${textFile.path}`);
    await shot("files-file.png");

    // 4) Read the Changes tab and pick a file changed by the task.
    const changesTabReady = await waitFor(pageTabExists, ["changes"], (exists) => (exists === true ? true : null),
      60000, "Changes tab");
    if (!changesTabReady.ok) throw new Error("the selected run has no Changes tab");
    const changesTab = await evaluate(pageOpenTab, "changes");
    record("Changes tab opened", changesTab.ok, changesTab.ok ? "" : changesTab.why);
    if (!changesTab.ok) throw new Error(changesTab.why);
    const changes = await waitChanges();
    if (!changes.ok) throw new Error("the Changes tab did not load");
    record("Changes tab readable", changes.value.error === null,
      changes.value.error || (changes.value.state ? changes.value.state : `${changes.value.paths.length} changed file(s)`));
    const changedPaths = changes.value.paths;

    const filesAgain = await evaluate(pageOpenTab, "files");
    if (!filesAgain.ok) throw new Error(filesAgain.why);
    const filesAgainListing = await waitListingAt("", "Files panel (again)");
    if (!filesAgainListing.ok) throw new Error("the Files panel did not reload at its root");

    const candidates = [];
    for (const raw of changedPaths) {
      const path = normalizeDiffPath(raw);
      if (path && !path.includes(" => ") && !candidates.some((candidate) => candidate.path === path)) {
        candidates.push({ path, raw });
      }
    }
    candidates.sort((a, b) => prefer(a.path) - prefer(b.path) || a.path.localeCompare(b.path));

    let evidence = null;
    let chosen = null;
    let attempts = 0;
    for (const candidate of candidates) {
      if (attempts >= 6) break;
      attempts += 1;
      const compare = await compareRefs(candidate.path);
      if (!compare.ok) continue;
      evidence = compare;
      chosen = candidate;
      break;
    }
    if (!evidence) {
      // No usable diff path (renames, binary, or an empty diff): a text file whose two refs differ is changed by the task.
      const fallbackPaths = [textFile.path, ...candidates.map((candidate) => candidate.path)];
      for (const path of fallbackPaths) {
        if (attempts >= 8) break;
        attempts += 1;
        const compare = await compareRefs(path);
        if (!compare.ok) continue;
        evidence = compare;
        chosen = { path, raw: path };
        break;
      }
    }
    if (!evidence || !chosen) {
      record("changed file after/before", false,
        `no changed file could be compared (${changedPaths.length} diff path(s), ${attempts} attempt(s))`);
      throw new Error("no file changed by the task could be shown on both refs");
    }
    changedFile = chosen.path;
    record("changed file found", true,
      `${chosen.path}${chosen.raw && normalizeDiffPath(chosen.raw) !== chosen.path ? ` (diff path ${chosen.raw})` : ""}`);
    record("After shown first", evidence.after.ref === "After", `Reference toggle: ${evidence.after.ref}`);
    record("After content is plain text", evidence.after.lineCount >= 1 && evidence.after.badRows === 0
      && evidence.after.extraElements === 0,
    `${evidence.after.lineCount} line row(s), ${evidence.after.badRows} bad row(s), ${evidence.after.extraElements} extra element(s)`);
    record("Before differs or is not present before this task", evidence.notPresent || evidence.differs,
      evidence.notPresent
        ? `Reference toggle: ${evidence.before.ref}; Before shows "${evidence.before.viewerState}"`
        : `Reference toggle: ${evidence.before.ref}; After ${evidence.after.lineCount} line(s) and Before ${evidence.before.lineCount} line(s) render different text`);
    await shot("files-before.png");

    // 5) Open the Changes tab diff for the chosen file.
    const diffTabReady = await waitFor(pageTabExists, ["changes"], (exists) => (exists === true ? true : null),
      20000, "Changes tab (diff)");
    if (!diffTabReady.ok) throw new Error("the selected run has no Changes tab for the diff");
    const diffTab = await evaluate(pageOpenTab, "changes");
    if (!diffTab.ok) throw new Error(diffTab.why);
    const diff = await waitChanges("Changes tab (diff)");
    if (!diff.ok) throw new Error("the Changes tab did not load for the diff");
    const labels = [...new Set([chosen.raw, chosen.path, ...changedPaths].filter(Boolean))];
    const scrolled = await evaluate(pageScrollToChange, labels);
    record("Changes diff section for the changed file", scrolled.ok,
      scrolled.ok
        ? `${scrolled.label}: ${scrolled.lines} diff line row(s), ${scrolled.hunks} hunk(s)${scrolled.note ? `, ${scrolled.note}` : ""}`
        : `${scrolled.why}; sections: ${(scrolled.sections || []).join(" | ")}`);
    record("Changes diff rendered content", scrolled.ok && (scrolled.lines > 0 || !!scrolled.note),
      scrolled.ok ? `${scrolled.lines} diff line row(s)` : "no section to render");
    await shot("files-diff.png");
  } catch (err) {
    record("driver run", false, errText(err));
  }
}

const result = {
  nonce,
  ok: checks.length > 0 && checks.every((check) => check.ok),
  task_id: taskId || null,
  run_id: targetRunId,
  changed_file: changedFile,
  checks,
  screenshots,
};
try { ws?.close(); } catch { /* already closed */ }
console.log(JSON.stringify(result));
process.exit(result.ok ? 0 : 1);
