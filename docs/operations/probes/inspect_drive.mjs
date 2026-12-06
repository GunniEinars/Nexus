// R9C (WS6): native element inspection driver for the REAL desktop build.
// Usage: node inspect_drive.mjs <cdp-port> <out-dir>
//
// This is the JavaScript port of the read-only probe docs/operations/probes/cdp_inspect.py (R2WC/R4F). It talks only to
// the loopback CDP port of the running desktop and calls only the probe's allow-list, plus the three methods the
// mission allows for a live qualification:
//   * Page.captureScreenshot (the screenshot the point mapping starts from),
//   * Page.enable (page domain readiness, same as the other UI drivers),
//   * Runtime.evaluate, only through navigation(), with the two fixed driver-authored functions below that click the
//     Connections nav item and the Mission Control nav item. No page text is ever evaluated and no free-form
//     expression is built from arguments.
//
// Every send goes through ensureAllowed(method), which throws before a frame is written. The D26 self-test calls it
// with DOM.setOuterHTML, Runtime.callFunctionOn, Input.dispatchMouseEvent and Page.navigate and checks that each is
// refused with no frame written, then checks that an allowed method (Page.getLayoutMetrics) does write its frame.
//
// For each target (sidebar "Mission Control", the shell health/status pill, the first Connections card) the driver:
//   1. resolves the CSS selector with DOM.getDocument + DOM.querySelector,
//   2. describes the node with DOM.describeNode (depth -1, pierce) and reads its bounded text,
//   3. takes its box (DOM.getBoxModel) and role/name (Accessibility.getPartialAXTree),
//   4. takes a screenshot and maps the box centre through the DPR derived from Page.getLayoutMetrics (css vs device
//      viewport, as cdp_inspect.layout_mapping), then back to a CSS point with the screenshot_to_viewport formula,
//   5. hit-tests that point with DOM.getNodeForLocation and checks the hit node is the target or a descendant
//      (backendNodeId membership in the described subtree).
// Open shadow roots and iframe documents are traversed; "none present" is reported when there are none; a closed
// shadow root is reported as not inspectable.
//
// Selectors come from the component sources:
//   * Mission Control: apps/desktop/src/App.tsx:46 (label) + shell/Sidebar.tsx:34,55-56 (nav[aria-label=Sections],
//     button.sb-item[aria-label]).
//   * Health pill: shell/Operations.tsx:7-16 (StatusPill, class "status-pill", aria-label "Operations: <state>"),
//     rendered in the shell header at App.tsx:234. It is the always-visible pill; the HealthBar
//     section[role=status][aria-label="Health"] (components/HealthBar.tsx:75) renders only inside the closed Operations
//     drawer (App.tsx:329), which this driver may not open with its narrow navigation allowance.
//   * First Connections card: views/ConnectionsView.tsx:269,366,449,682,706,769,834,892,937 (section.card.cv-card),
//     inside div.cv-connections (ConnectionsView.tsx:1049).
//
// Read-only apart from the two navigation clicks. The result is a single JSON object printed last; exit code 0 only
// when every check passed.
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { randomUUID } from "node:crypto";

const [portArg, outDir] = process.argv.slice(2);
const nonce = `r9c-${randomUUID()}`;
const checks = [];
const screenshots = [];

const MAX_TEXT = 500;
const MAX_NAME = 300;
const MAX_NODES = 20000;
const MAX_SHADOW_ROOTS = 32;
const MAX_FRAMES = 16;

// cdp_inspect.py ALLOWED_METHODS, verbatim, plus the three methods this mission allows (see the header).
const ALLOWED_METHODS = new Set([
  "DOM.enable",
  "DOM.disable",
  "DOM.getDocument",
  "DOM.getNodeForLocation",
  "DOM.describeNode",
  "DOM.querySelector",
  "DOM.getBoxModel",
  "Page.getLayoutMetrics",
  "Accessibility.enable",
  "Accessibility.disable",
  "Accessibility.getPartialAXTree",
  "Page.captureScreenshot",
  "Page.enable",
  "Runtime.evaluate",
]);

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const record = (name, ok, detail = "") => {
  checks.push({ name, ok: !!ok, detail: String(detail).slice(0, 700) });
  return !!ok;
};
const errText = (err) => {
  if (err && err.cause && err.cause.code) return `${err.message || "error"} (${err.cause.code})`;
  return err && err.message ? String(err.message) : String(err);
};
const bounded = (value, limit = MAX_TEXT) => {
  if (value === null || value === undefined) return null;
  const text = String(value);
  return text.length > limit ? `${text.slice(0, limit)}...[truncated]` : text;
};
const round = (value) => (Number.isFinite(value) ? Math.round(value * 100) / 100 : null);
const isPositiveInt = (value) => Number.isInteger(value) && value > 0;

const outDirOk = typeof outDir === "string" && outDir.trim() !== "";
const port = typeof portArg === "string" && /^\d{1,5}$/.test(portArg) ? Number(portArg) : NaN;
const portOk = Number.isInteger(port) && port > 0 && port <= 65535;

let ws = null;
let framesSent = 0;

/** The driver's own guard: throws synchronously, before any frame is written. */
const ensureAllowed = (method) => {
  if (typeof method !== "string" || !ALLOWED_METHODS.has(method)) {
    throw new Error(`CDP method ${JSON.stringify(method)} is not in the read-only allow-list`);
  }
};

const writeFrame = (text) => {
  framesSent += 1;
  ws.send(text);
};

const send = (method, params = {}) => {
  ensureAllowed(method); // synchronous: a refused method never reaches the socket
  const i = ++send.id;
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      send.pending.delete(i);
      reject(new Error(`CDP ${method} timed out`));
    }, 60000);
    send.pending.set(i, (msg) => {
      clearTimeout(timer);
      if (msg.error) reject(new Error(`CDP ${method}: ${msg.error.message || "error"}`));
      else resolve(msg.result || {});
    });
    writeFrame(JSON.stringify({ id: i, method, params }));
  });
};
send.id = 0;
send.pending = new Map();

// ------------------------------------------------------------------ fixed navigation (the only Runtime.evaluate use)
// These two functions are fixed, driver-authored expressions with no arguments and no page text.
function pageOpenConnections() {
  const button = document.querySelector('nav[aria-label="Sections"] button.sb-item[aria-label="Connections"]');
  if (!button) return false;
  button.click();
  return true;
}

function pageOpenMissionControl() {
  const button = document.querySelector('nav[aria-label="Sections"] button.sb-item[aria-label="Mission Control"]');
  if (!button) return false;
  button.click();
  return true;
}

const navigate = async (fn) => {
  const out = await send("Runtime.evaluate", { expression: `(${fn.toString()})()`, returnByValue: true });
  if (out.exceptionDetails) {
    const detail = out.exceptionDetails.exception?.description || out.exceptionDetails.text || "unknown";
    throw new Error(`navigation function threw: ${String(detail).slice(0, 300)}`);
  }
  return out.result ? out.result.value === true : false;
};

// ------------------------------------------------------------------ mapping (ported from cdp_inspect.py)
const finite = (value) => (typeof value === "number" && Number.isFinite(value) ? value : null);
const viewportDict = (metrics, key) => {
  const value = metrics && typeof metrics === "object" ? metrics[key] : null;
  return value && typeof value === "object" ? value : {};
};

/** Derive CSS viewport size, DPR and scroll offset from Page.getLayoutMetrics (cdp_inspect.layout_mapping). */
const layoutMapping = (metrics) => {
  const cssLayout = viewportDict(metrics, "cssLayoutViewport").clientWidth !== undefined
    ? viewportDict(metrics, "cssLayoutViewport") : viewportDict(metrics, "layoutViewport");
  const deviceLayout = viewportDict(metrics, "layoutViewport");
  const cssVisual = viewportDict(metrics, "cssVisualViewport").clientWidth !== undefined
    ? viewportDict(metrics, "cssVisualViewport") : viewportDict(metrics, "visualViewport");
  const width = finite(cssLayout.clientWidth);
  const height = finite(cssLayout.clientHeight);
  if (width === null || width <= 0 || height === null || height <= 0) {
    throw new Error("Page.getLayoutMetrics returned no usable CSS viewport size");
  }
  let ratio = 1.0;
  const deviceWidth = finite(deviceLayout.clientWidth);
  if (deviceWidth !== null && deviceWidth > 0) {
    const candidate = deviceWidth / width;
    if (Number.isFinite(candidate) && candidate > 0) ratio = candidate;
  }
  const scrollX = finite(cssVisual.pageX);
  const scrollY = finite(cssVisual.pageY);
  return {
    width,
    height,
    devicePixelRatio: ratio,
    scrollX: scrollX === null ? 0 : scrollX,
    scrollY: scrollY === null ? 0 : scrollY,
  };
};

/** screenshot_to_viewport: screenshot device pixels -> CSS point, adding the capture-origin scroll offset. */
const screenshotToViewport = (xPx, yPx, { dpr, scrollX = 0, scrollY = 0 }) => {
  if (!Number.isFinite(xPx)) throw new Error("screenshot x must be a finite number");
  if (!Number.isFinite(yPx)) throw new Error("screenshot y must be a finite number");
  if (!Number.isFinite(scrollX)) throw new Error("scroll_x must be a finite number");
  if (!Number.isFinite(scrollY)) throw new Error("scroll_y must be a finite number");
  if (!Number.isFinite(dpr) || dpr <= 0) throw new Error("device_pixel_ratio must be a positive finite number");
  return { x: xPx / dpr + scrollX, y: yPx / dpr + scrollY };
};

const pngSize = (bytes) => {
  if (!bytes || bytes.length < 24) return null;
  const signature = [137, 80, 78, 71, 13, 10, 26, 10];
  for (let i = 0; i < signature.length; i += 1) if (bytes[i] !== signature[i]) return null;
  return { width: bytes.readUInt32BE(16), height: bytes.readUInt32BE(20) };
};

const quadRect = (quad) => {
  if (!Array.isArray(quad) || quad.length < 8) return null;
  let left = Infinity;
  let top = Infinity;
  let right = -Infinity;
  let bottom = -Infinity;
  for (let i = 0; i + 1 < quad.length; i += 2) {
    const x = quad[i];
    const y = quad[i + 1];
    if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
    if (x < left) left = x;
    if (x > right) right = x;
    if (y < top) top = y;
    if (y > bottom) bottom = y;
  }
  return { left, top, right, bottom };
};

const intersect = (a, b) => {
  const left = Math.max(a.left, b.left);
  const top = Math.max(a.top, b.top);
  const right = Math.min(a.right, b.right);
  const bottom = Math.min(a.bottom, b.bottom);
  return right > left && bottom > top ? { left, top, right, bottom } : null;
};

// ------------------------------------------------------------------ CDP DOM helpers
const describeNode = async (reference, depth, pierce = true) => {
  const out = await send("DOM.describeNode", { ...reference, depth, pierce });
  return out.node && typeof out.node === "object" ? out.node : null;
};

const querySelectorNodeId = async (selector) => {
  if (typeof selector !== "string" || selector.trim() === "") throw new Error("CSS selector must not be empty");
  const document = await send("DOM.getDocument", { depth: 0 });
  const rootId = document.root && document.root.nodeId;
  if (!isPositiveInt(rootId)) throw new Error("DOM.getDocument returned no root node id");
  const match = await send("DOM.querySelector", { nodeId: rootId, selector });
  return match && isPositiveInt(match.nodeId) ? match.nodeId : 0;
};

const waitForSelector = async (selector, timeoutMs, label) => {
  const deadline = Date.now() + timeoutMs;
  let last = 0;
  while (Date.now() < deadline) {
    last = await querySelectorNodeId(selector);
    if (last > 0) return { ok: true, nodeId: last, last };
    await sleep(200);
  }
  return { ok: false, nodeId: 0, last };
};

const waitForNoSelector = async (selector, timeoutMs, label) => {
  const deadline = Date.now() + timeoutMs;
  let last = 0;
  while (Date.now() < deadline) {
    last = await querySelectorNodeId(selector);
    if (last === 0) return { ok: true, last };
    await sleep(200);
  }
  return { ok: false, last };
};

const attributesOf = (node) => {
  const attrs = {};
  if (!node || !Array.isArray(node.attributes)) return attrs;
  const wanted = new Set(["id", "class", "role", "aria-label", "aria-labelledby", "aria-current", "type", "href"]);
  const pairs = Math.min(Math.floor(node.attributes.length / 2), 256);
  for (let i = 0; i < pairs; i += 1) {
    const name = String(node.attributes[i * 2]);
    const value = node.attributes[i * 2 + 1];
    if (wanted.has(name)) attrs[name] = bounded(value, MAX_NAME);
  }
  return attrs;
};

const backendIdOf = (node) => (node && isPositiveInt(node.backendNodeId) ? node.backendNodeId : null);
const referenceOf = (node, fallbackNodeId) => {
  const backend = backendIdOf(node);
  if (backend !== null) return { backendNodeId: backend };
  return isPositiveInt(fallbackNodeId) ? { nodeId: fallbackNodeId } : null;
};

/** Bounded text of the described subtree (text nodes), including open shadow roots and iframe documents. */
const collectText = (root, limit = MAX_TEXT) => {
  const parts = [];
  let visited = 0;
  const walk = (node) => {
    if (!node || visited >= MAX_NODES) return;
    visited += 1;
    if (node.nodeType === 3 && typeof node.nodeValue === "string") {
      const piece = node.nodeValue.trim();
      if (piece) parts.push(piece);
    }
    if (Array.isArray(node.shadowRoots)) {
      for (const shadowRoot of node.shadowRoots) {
        if (shadowRoot && shadowRoot.shadowRootType !== "closed") walk(shadowRoot);
      }
    }
    if (node.contentDocument && typeof node.contentDocument === "object") walk(node.contentDocument);
    if (Array.isArray(node.children)) for (const child of node.children) walk(child);
  };
  walk(root);
  return bounded(parts.join(" ").replace(/\s+/g, " ").trim(), limit) || "";
};

/** Shadow-root / iframe context: open roots and frames are traversed; a closed root is not inspectable. */
const scanStructure = (root) => {
  const shadowRoots = [];
  const frames = [];
  let closedShadowRoot = false;
  let visited = 0;
  const walk = (node) => {
    if (!node || visited >= MAX_NODES) return;
    visited += 1;
    if (Array.isArray(node.shadowRoots)) {
      for (const shadowRoot of node.shadowRoots) {
        if (!shadowRoot || shadowRoots.length >= MAX_SHADOW_ROOTS) continue;
        const type = typeof shadowRoot.shadowRootType === "string" ? shadowRoot.shadowRootType : "open";
        const inspectable = type !== "closed";
        shadowRoots.push({ type, inspectable, nodeName: bounded(shadowRoot.nodeName, 80) });
        if (!inspectable) closedShadowRoot = true;
        else walk(shadowRoot);
      }
    }
    if (node.contentDocument && typeof node.contentDocument === "object") {
      if (frames.length < MAX_FRAMES) {
        frames.push({
          url: bounded(node.contentDocument.documentURL, MAX_NAME),
          frameId: bounded(node.contentDocument.frameId, 120),
        });
      }
      walk(node.contentDocument);
    }
    if (Array.isArray(node.children)) for (const child of node.children) walk(child);
  };
  walk(root);
  let note;
  if (closedShadowRoot) note = "closed shadow root is not inspectable";
  else if (shadowRoots.length > 0 && frames.length > 0) note = "open shadow root and iframe document traversed";
  else if (shadowRoots.length > 0) note = "open shadow root traversed";
  else if (frames.length > 0) note = "iframe document traversed";
  else note = "none present";
  return { shadowRoots, frames, closedShadowRoot, inspectable: !closedShadowRoot, note };
};

const collectBackendIds = (root) => {
  const ids = new Set();
  let visited = 0;
  const walk = (node) => {
    if (!node || visited >= MAX_NODES) return;
    visited += 1;
    const backend = backendIdOf(node);
    if (backend !== null) ids.add(backend);
    if (Array.isArray(node.shadowRoots)) for (const shadowRoot of node.shadowRoots) walk(shadowRoot);
    if (node.contentDocument && typeof node.contentDocument === "object") walk(node.contentDocument);
    if (Array.isArray(node.children)) for (const child of node.children) walk(child);
  };
  walk(root);
  return ids;
};

const axScalar = (value) => {
  if (value === null || value === undefined) return null;
  if (typeof value === "object") return axScalar(value.value);
  if (typeof value === "string") return bounded(value, MAX_NAME);
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  if (typeof value === "boolean") return value;
  return null;
};

const axView = (result, backendId) => {
  const nodes = result && Array.isArray(result.nodes) ? result.nodes : [];
  if (nodes.length === 0) return { role: null, name: null, description: null, ignored: null, properties: 0, error: "no AX node returned" };
  const chosen = nodes.find((node) => node && node.backendDOMNodeId === backendId)
    || nodes.find((node) => node && !node.ignored)
    || nodes[0];
  return {
    role: axScalar(chosen.role),
    name: axScalar(chosen.name),
    description: axScalar(chosen.description),
    ignored: chosen.ignored === true,
    properties: Array.isArray(chosen.properties) ? chosen.properties.length : 0,
    error: null,
  };
};

const boxView = (model) => {
  if (!model || typeof model !== "object") return null;
  const view = {};
  for (const key of ["content", "padding", "border", "margin"]) {
    if (Array.isArray(model[key])) view[key] = model[key];
  }
  for (const key of ["width", "height"]) {
    if (Number.isFinite(model[key])) view[key] = model[key];
  }
  return Object.keys(view).length > 0 ? view : null;
};

const nodeView = (node) => ({
  nodeName: bounded(node && node.nodeName, 80),
  localName: bounded(node && node.localName, 80),
  nodeType: node && Number.isInteger(node.nodeType) ? node.nodeType : null,
  backendNodeId: backendIdOf(node),
});

const capture = async (name) => {
  try {
    const out = await send("Page.captureScreenshot", { format: "png" });
    if (!out.data) throw new Error("no image data");
    const bytes = Buffer.from(out.data, "base64");
    writeFileSync(join(outDir, name), bytes);
    screenshots.push(name);
    const size = pngSize(bytes);
    record(`screenshot ${name}`, true, `${bytes.length} bytes${size ? `, ${size.width}x${size.height} px` : ""}`);
    return { ok: true, bytes, size };
  } catch (err) {
    record(`screenshot ${name}`, false, errText(err));
    return { ok: false, bytes: null, size: null };
  }
};

// ------------------------------------------------------------------ one target
const TARGETS = [
  {
    target: "Mission Control sidebar item",
    selector: 'nav[aria-label="Sections"] button.sb-item[aria-label="Mission Control"]',
    screenshot: "inspect-mission-control.png",
  },
  {
    target: "health pill",
    selector: "header.page-header .page-actions button.status-pill",
    screenshot: "inspect-health.png",
  },
  {
    target: "first Connections card",
    selector: "div.cv-connections section.cv-card",
    screenshot: "inspect-connections-card.png",
  },
];

async function inspectTarget(spec) {
  const result = {
    target: spec.target,
    selector: spec.selector,
    found: false,
    name: null,
    text: null,
    role: null,
    ariaLabel: null,
    box: null,
    hitMatches: false,
    node: null,
    accessibility: null,
    structure: null,
    geometry: null,
  };

  let nodeId = 0;
  try {
    const found = await waitForSelector(spec.selector, 45000, `target ${spec.target}`);
    nodeId = found.nodeId;
  } catch (err) {
    record(`target ${spec.target}: element found`, false, `${spec.selector}: ${errText(err)}`);
    return result;
  }
  result.found = nodeId > 0;
  if (!record(`target ${spec.target}: element found`, result.found, `selector ${spec.selector} (nodeId ${nodeId || "none"})`)) {
    return result;
  }

  let described = null;
  let reference = null;
  let backendId = null;
  try {
    described = await describeNode({ nodeId }, -1, true);
    if (!described) throw new Error("DOM.describeNode returned no node");
    reference = referenceOf(described, nodeId);
    backendId = backendIdOf(described);
    if (!reference) throw new Error("the described node has no usable reference");
    result.node = nodeView(described);
    const attributes = attributesOf(described);
    result.ariaLabel = attributes["aria-label"] ?? null;
    record(`target ${spec.target}: described`, true,
      `${result.node.nodeName || "node"} backendNodeId ${backendId ?? "none"}; aria-label ${JSON.stringify(result.ariaLabel)}; aria-labelledby ${JSON.stringify(attributes["aria-labelledby"] ?? null)}`);
  } catch (err) {
    record(`target ${spec.target}: described`, false, errText(err));
    return result;
  }

  try {
    result.text = collectText(described, MAX_TEXT);
    record(`target ${spec.target}: bounded text`, result.text.length > 0, JSON.stringify(result.text));
  } catch (err) {
    record(`target ${spec.target}: bounded text`, false, errText(err));
  }

  try {
    result.structure = scanStructure(described);
    record(`target ${spec.target}: shadow root / iframe traversal`, true,
      `${result.structure.note}; ${result.structure.shadowRoots.length} shadow root(s), ${result.structure.frames.length} frame(s)${result.structure.closedShadowRoot ? "; closed root not inspectable" : ""}`);
  } catch (err) {
    record(`target ${spec.target}: shadow root / iframe traversal`, false, errText(err));
  }

  try {
    const out = await send("DOM.getBoxModel", reference);
    result.box = boxView(out.model);
    record(`target ${spec.target}: box model`, !!(result.box && Array.isArray(result.box.content)),
      result.box ? `content ${JSON.stringify(result.box.content)} width ${result.box.width} height ${result.box.height}` : "no content quad");
  } catch (err) {
    record(`target ${spec.target}: box model`, false, errText(err));
  }

  try {
    const out = await send("Accessibility.getPartialAXTree", { ...reference, fetchRelatives: true });
    result.accessibility = axView(out, backendId);
    if (result.accessibility.error) throw new Error(result.accessibility.error);
    result.role = result.accessibility.role;
    result.name = result.accessibility.name;
    record(`target ${spec.target}: accessibility role/name`, result.role !== null || result.name !== null,
      `role ${JSON.stringify(result.role)}, name ${JSON.stringify(result.name)}, ignored ${result.accessibility.ignored}, ${result.accessibility.properties} propert${result.accessibility.properties === 1 ? "y" : "ies"}`);
  } catch (err) {
    record(`target ${spec.target}: accessibility role/name`, false, errText(err));
    if (!result.accessibility) result.accessibility = { role: null, name: null, error: errText(err) };
  }

  if (!result.box || !Array.isArray(result.box.content)) return result;

  let hitPoint = null;
  try {
    const metrics = await send("Page.getLayoutMetrics");
    const mapping = layoutMapping(metrics);
    const shot = await capture(spec.screenshot);
    if (!shot.ok) throw new Error("the screenshot could not be captured");
    if (shot.size) {
      const expected = { width: mapping.width * mapping.devicePixelRatio, height: mapping.height * mapping.devicePixelRatio };
      record(`target ${spec.target}: screenshot dimensions recorded against the CSS viewport at the DPR`, true,
        `screenshot ${shot.size.width}x${shot.size.height}, css ${mapping.width}x${mapping.height} at DPR ${round(mapping.devicePixelRatio)} (expected about ${round(expected.width)}x${round(expected.height)}; delta ${round(shot.size.width - expected.width)}x${round(shot.size.height - expected.height)})`);
    }

    const rect = quadRect(result.box.content);
    if (!rect) throw new Error("the content quad is not usable");
    const pageCentreX = (rect.left + rect.right) / 2;
    const pageCentreY = (rect.top + rect.bottom) / 2;
    const viewportRect = {
      left: rect.left - mapping.scrollX,
      top: rect.top - mapping.scrollY,
      right: rect.right - mapping.scrollX,
      bottom: rect.bottom - mapping.scrollY,
    };
    const viewportCentre = { x: pageCentreX - mapping.scrollX, y: pageCentreY - mapping.scrollY };
    const screenshotCentre = {
      x: viewportCentre.x * mapping.devicePixelRatio,
      y: viewportCentre.y * mapping.devicePixelRatio,
    };
    const mappedCentre = screenshotToViewport(screenshotCentre.x, screenshotCentre.y,
      { dpr: mapping.devicePixelRatio, scrollX: 0, scrollY: 0 });

    // DOM.getNodeForLocation takes viewport-relative CSS pixels. If the box centre is below the fold (a card can be
    // taller than the viewport), hit-test the centre of the box's visible intersection instead and say so.
    const viewportBounds = { left: 0, top: 0, right: mapping.width, bottom: mapping.height };
    const inside = mappedCentre.x >= 0 && mappedCentre.y >= 0
      && mappedCentre.x <= mapping.width && mappedCentre.y <= mapping.height;
    let point = mappedCentre;
    let usedVisibleIntersection = false;
    if (!inside) {
      const visible = intersect(viewportRect, viewportBounds);
      if (visible) {
        point = { x: (visible.left + visible.right) / 2, y: (visible.top + visible.bottom) / 2 };
        usedVisibleIntersection = true;
      }
    }
    hitPoint = { x: Math.round(point.x), y: Math.round(point.y) };
    result.geometry = {
      cssViewport: { width: mapping.width, height: mapping.height },
      devicePixelRatio: mapping.devicePixelRatio,
      scroll: { x: mapping.scrollX, y: mapping.scrollY },
      screenshotPixels: shot.size ? { width: shot.size.width, height: shot.size.height } : null,
      boxCentreCss: { x: round(pageCentreX), y: round(pageCentreY) },
      screenshotCentre: { x: round(screenshotCentre.x), y: round(screenshotCentre.y) },
      mappedCssPoint: { x: round(mappedCentre.x), y: round(mappedCentre.y) },
      hitCssPoint: { x: hitPoint.x, y: hitPoint.y },
      usedVisibleIntersection,
    };
    record(`target ${spec.target}: DPR point mapping`, Number.isFinite(mappedCentre.x) && Number.isFinite(mappedCentre.y),
      `box centre (${round(pageCentreX)}, ${round(pageCentreY)}) css; DPR ${round(mapping.devicePixelRatio)}; screenshot point (${round(screenshotCentre.x)}, ${round(screenshotCentre.y)}); mapped css point (${round(mappedCentre.x)}, ${round(mappedCentre.y)})${usedVisibleIntersection ? "; hit point clamped to the visible box intersection" : ""}`);

    const location = await send("DOM.getNodeForLocation", {
      x: hitPoint.x,
      y: hitPoint.y,
      includeUserAgentShadowDOM: false,
    });
    let hitBackendId = location && isPositiveInt(location.backendNodeId) ? location.backendNodeId : null;
    let hitNodeName = null;
    if (hitBackendId === null && location && isPositiveInt(location.nodeId)) {
      try {
        const hitNode = await describeNode({ nodeId: location.nodeId }, 0, false);
        hitBackendId = backendIdOf(hitNode);
        hitNodeName = bounded(hitNode && hitNode.nodeName, 80);
      } catch {
        // Leave the hit node unnamed; the match check below reports it as no match.
      }
    }
    const subtree = collectBackendIds(described);
    if (backendId !== null) subtree.add(backendId);
    result.hitMatches = hitBackendId !== null && subtree.has(hitBackendId);
    record(`target ${spec.target}: hit test resolves to the target or a descendant`, result.hitMatches,
      `point (${hitPoint.x}, ${hitPoint.y}) -> backendNodeId ${hitBackendId ?? "none"}${hitNodeName ? ` (${hitNodeName})` : ""}; target backendNodeId ${backendId ?? "none"}; ${subtree.size} node(s) in the described subtree`);
  } catch (err) {
    record(`target ${spec.target}: hit test resolves to the target or a descendant`, false,
      hitPoint ? `point (${hitPoint.x}, ${hitPoint.y}): ${errText(err)}` : errText(err));
  }

  return result;
}

// ------------------------------------------------------------------ main
const results = [];
let refused = [];
try {
  record("arguments: CDP port", portOk, portOk ? String(port) : `got ${JSON.stringify(portArg)}`);
  record("arguments: output directory", outDirOk, outDirOk ? outDir : "an output directory is required");
  if (!portOk || !outDirOk) throw new Error("invalid arguments; refusing to connect");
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
  record("CDP connected", true, `loopback port ${port}`);

  // Domains used by the inspection. All three methods are in the allow-list.
  await send("DOM.enable");
  await send("Accessibility.enable");
  await send("Page.enable");

  // D26 refusal self-test: the guard must throw synchronously, before a frame is written.
  refused = [
    ["DOM.setOuterHTML", { nodeId: 1, outerHTML: "<div></div>" }],
    ["Runtime.callFunctionOn", { functionDeclaration: "() => 1" }],
    ["Input.dispatchMouseEvent", { type: "mousePressed", x: 1, y: 1, button: "left", clickCount: 1 }],
    ["Page.navigate", { url: "http://127.0.0.1/" }],
  ].map(([method, params]) => {
    const before = framesSent;
    let threw = false;
    let detail = "";
    try {
      send(method, params).catch(() => {});
    } catch (err) {
      threw = true;
      detail = errText(err);
    }
    return { method, threw, framesBefore: before, framesAfter: framesSent, detail };
  });
  const refusedOk = refused.every((entry) => entry.threw && entry.framesBefore === entry.framesAfter);
  record("refusal (D26): non-read-only CDP methods rejected before any frame", refusedOk,
    refused.map((entry) => `${entry.method}: ${entry.threw ? "threw" : "DID NOT THROW"}, frames ${entry.framesBefore}->${entry.framesAfter}`).join("; "));

  const allowedBefore = framesSent;
  await send("Page.getLayoutMetrics");
  const allowedAfter = framesSent;
  record("legit path (D26): an allowed method passes the guard and writes its frame", allowedAfter === allowedBefore + 1,
    `Page.getLayoutMetrics frames ${allowedBefore}->${allowedAfter}`);

  // The app shell and the two always-visible targets.
  const nav = await waitForSelector('nav[aria-label="Sections"]', 60000, "app nav");
  const header = await waitForSelector("header.page-header", 30000, "page header");
  record("app shell rendered", nav.ok && header.ok,
    `nav ${nav.ok ? "present" : "missing"}, header ${header.ok ? "present" : "missing"}`);

  results.push(await inspectTarget(TARGETS[0]));
  results.push(await inspectTarget(TARGETS[1]));

  // Navigate to Connections with the fixed driver-authored expression, inspect the first card, then return.
  try {
    const opened = await navigate(pageOpenConnections);
    record("navigation: clicked the Connections nav item", opened,
      opened ? "fixed Runtime.evaluate expression" : "the fixed expression did not click");
  } catch (err) {
    record("navigation: clicked the Connections nav item", false, errText(err));
  }
  const connectionsSelected = await waitForSelector(
    'nav[aria-label="Sections"] button.sb-item[aria-label="Connections"][aria-current="page"]', 20000, "Connections selected");
  record("navigation: Connections view selected", connectionsSelected.ok, connectionsSelected.ok ? "aria-current=page" : "not selected");
  const connectionsView = await waitForSelector("div.cv-connections", 45000, "Connections view");
  record("navigation: Connections view rendered", connectionsView.ok, connectionsView.ok ? "div.cv-connections" : "missing");
  results.push(await inspectTarget(TARGETS[2]));

  try {
    const returned = await navigate(pageOpenMissionControl);
    record("navigation: clicked the Mission Control nav item", returned,
      returned ? "fixed Runtime.evaluate expression" : "the fixed expression did not click");
  } catch (err) {
    record("navigation: clicked the Mission Control nav item", false, errText(err));
  }
  const missionSelected = await waitForSelector(
    'nav[aria-label="Sections"] button.sb-item[aria-label="Mission Control"][aria-current="page"]', 20000, "Mission Control selected");
  record("navigation: returned to Mission Control", missionSelected.ok, missionSelected.ok ? "aria-current=page" : "not selected");
  const leftConnections = await waitForNoSelector("div.cv-connections", 15000, "Connections view left");
  record("navigation: Connections view left", leftConnections.ok, leftConnections.ok ? "div.cv-connections is gone" : "still present");

  const result = {
    nonce,
    ok: checks.length > 0 && checks.every((check) => check.ok),
    driver: "inspect_drive.mjs",
    port,
    frames_sent: framesSent,
    refusals: refused,
    targets: results,
    checks,
    screenshots,
  };
  try { ws?.close(); } catch { /* already closed */ }
  console.log(JSON.stringify(result));
  process.exit(result.ok ? 0 : 1);
} catch (err) {
  record("driver run", false, errText(err));
  const result = {
    nonce,
    ok: false,
    driver: "inspect_drive.mjs",
    port: portOk ? port : null,
    frames_sent: framesSent,
    refusals: refused,
    targets: results,
    checks,
    screenshots,
  };
  try { ws?.close(); } catch { /* already closed */ }
  console.log(JSON.stringify(result));
  process.exit(1);
}
