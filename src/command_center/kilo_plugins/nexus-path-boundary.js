// NEXUS filesystem boundary for Kilo sessions (D114, owner mandate RGSEARCH).
//
// Incident 2026-12-07: a Kilo session called the grep tool with the Windows profile root as its path; ripgrep walked
// the profile and hydrated cloud-only files from the corporate OneDrive. This plugin refuses such calls BEFORE the tool
// runs, in JavaScript only (no Python, no network, no file enumeration), so it still works when the content-free guard
// cannot start its interpreter.
//
// Refused (fail closed):
//   * any filesystem or shell tool when the session directory itself is a broad root (incorrect working directory);
//   * recursive tools (grep, glob, list, codesearch) and recursive shell commands (rg, grep -r, findstr /s,
//     Get-ChildItem -Recurse, dir /s, tree, find, robocopy, xcopy) whose target is a broad root;
//   * any tool or shell command that names a path inside a protected user tree.
// Broad roots: a drive root, a UNC share root, X:/Users, any profile root X:/Users/<name>, the profile named by the
// environment, and every protected user tree. Protected user trees: OneDrive* folders of any profile, the OneDrive
// roots named by the environment, and the Documents, Desktop, Downloads, Pictures, Videos and Music folders.
// Targets are judged lexically first (no filesystem access for a protected name), then through the real path of their
// deepest existing ancestor, so junctions, symbolic links, `..` traversal, 8.3 names and `\\?\` prefixes resolve.
//
// Owner authorization for an external path: list it in nexus-path-boundary.allow.json next to this file
// ({"allow": ["D:/Data/Shared project"]}). A path inside an allowed folder is not refused. An entry that is itself a
// drive root, X:/Users or a profile root is ignored: those can never be authorized wholesale.
//
// Only the plugin is exported: Kilo calls every export of a plugin module as a plugin.
//
// This is an in-process guard of the agent harness, not an operating-system boundary: a shell command can hide a path
// (variables, encoding) from any text check. It removes the accidental and the obvious; OS-level containment is the
// restricted-workers profile (Low integrity).
import { readFileSync, realpathSync, existsSync, statSync } from "node:fs"
import { createHash } from "node:crypto"
import { homedir } from "node:os"
import { dirname, join, resolve, isAbsolute } from "node:path"
import { fileURLToPath } from "node:url"

const RECURSIVE_TOOLS = new Set(["grep", "glob", "list", "codesearch"])
const FILE_TOOLS = new Set(["read", "write", "edit", "multiedit", "patch", "apply_patch", "lsp"])
const SHELL_TOOLS = new Set(["bash", "shell", "powershell"])
const KNOWN_FOLDERS = ["documents", "desktop", "downloads", "pictures", "videos", "music"]
const PATH_KEYS = ["path", "filePath", "file_path", "filepath", "directory", "dir", "cwd", "workdir", "root"]
const RECURSIVE_SHELL = new RegExp(
  [
    String.raw`(?:^|[\s;&|("'])rg(?:\.exe)?(?=\s|$)`,
    String.raw`\bgrep\b[^\n;|]*\s-(?:[A-Za-z]*[rR][A-Za-z]*|-recursive)\b`,
    String.raw`\bfindstr\b[^\n;|]*\s/s\b`,
    String.raw`(?:\bget-childitem\b|\bgci\b|\bls\b|\bdir\b)[^\n;|]*\s-(?:r(?:e(?:c(?:u(?:r(?:s(?:e)?)?)?)?)?)?|de(?:p(?:t(?:h)?)?)?)\b`,
    String.raw`\bselect-string\b[^\n;|]*-r(?:e(?:c(?:u(?:r(?:s(?:e)?)?)?)?)?)?\b`,
    String.raw`\bdir\b[^\n;|]*\s/s\b`,
    String.raw`(?:^|[\s;&|("'])(?:tree|find|where)(?:\.com|\.exe)?\s`,
    String.raw`\brobocopy\b|\bxcopy\b|\bcopy-item\b[^\n;|]*-r`,
    String.raw`\bos\.walk\s*\(|\.rglob\s*\(|\bscandir\s*\(`,
  ].join("|"),
  "i",
)
const HOME_SHORTHAND = /(?:^|[\s"'=(])~(?=[\\/\s"']|$)|\$home\b|\$env:(?:userprofile|home|onedrive\w*)\b|%(?:userprofile|homepath|onedrive\w*)%/i

function norm(p) {
  let s = String(p).replace(/\\/g, "/")
  s = s.replace(/^\/\/[?.]\/(?:unc\/)?/i, (m) => (/unc/i.test(m) ? "//" : ""))   // \\?\, \\.\ and \\?\UNC\
  // D152 (PROTLIST 3): a local administrative share is the local drive (\\localhost\c$\x, \\127.0.0.1\c$\x)
  s = s.replace(/^\/\/(?:localhost|127\.0\.0\.1|\[?::1\]?)\/([a-z])\$(?=\/|$)/i, (_, d) => `${d}:`)
  s = s.replace(/^\/([a-z])(?=\/|$)/i, (_, d) => `${d}:`)          // Git Bash /c/... form
  s = s.replace(/\/+$/, "")
  if (/^[a-z]:$/i.test(s)) s += "/"
  return s.toLowerCase()
}

function within(p, root) {
  if (!root) return false
  const r = root.endsWith("/") ? root : root + "/"
  return p === root || p.startsWith(r)
}

function envRoots() {
  const out = []
  for (const k of ["OneDrive", "OneDriveCommercial", "OneDriveConsumer"]) {
    if (process.env[k]) out.push(norm(process.env[k]))
  }
  return out
}

function profiles() {
  const out = new Set()
  for (const v of [process.env.USERPROFILE, homedir()]) if (v) out.add(norm(v))
  return [...out]
}

// Lexical classification. Returns a reason for a broad root, "tree:<reason>" for a path inside a protected tree, or null.
function classify(p) {
  const s = norm(p)
  if (/^[a-z]:\/?$/.test(s)) return "a drive root"
  if (/^\/\/[^/]+(?:\/[^/]+)?$/.test(s)) return "a network share root"
  const m = s.match(/^([a-z]:)\/users(?:\/([^/]+)(?:\/([^/]+))?)?/)
  if (m) {
    if (!m[2]) return "the Users folder"
    if (!m[3] && s === `${m[1]}/users/${m[2]}`) return "a user profile root"
    const top = m[3] || ""
    if (top.startsWith("onedrive")) return "tree:a OneDrive folder"
    if (KNOWN_FOLDERS.includes(top)) return "tree:a personal user folder"
  }
  for (const r of envRoots()) if (within(s, r)) return "tree:a OneDrive folder"
  for (const h of profiles()) {
    if (s === h) return "a user profile root"
    for (const k of KNOWN_FOLDERS) if (within(s, `${h}/${k}`)) return "tree:a personal user folder"
    if (s.startsWith(h + "/onedrive")) return "tree:a OneDrive folder"
  }
  return null
}

// The real path of the deepest existing ancestor, with the remainder re-attached (resolves junctions and links).
function realOf(abs) {
  let cur = abs
  const rest = []
  for (let i = 0; i < 64; i++) {
    try {
      if (existsSync(cur)) return join(realpathSync.native(cur), ...rest.reverse())
    } catch {
      return abs
    }
    const up = dirname(cur)
    if (up === cur) return abs
    rest.push(cur.slice(up.length).replace(/^[\\/]/, ""))
    cur = up
  }
  return abs
}

function allowList() {
  try {
    const here = dirname(fileURLToPath(import.meta.url))
    const data = JSON.parse(readFileSync(join(here, "nexus-path-boundary.allow.json"), "utf-8"))
    return (Array.isArray(data.allow) ? data.allow : [])
      .map(norm)
      .filter((a) => { const c = classify(a); return !(c && !c.startsWith("tree:")) })
  } catch {
    return []
  }
}

// Raw forms Node's resolve does not know: Git Bash /c/..., and the \\?\ (or \\?\UNC\) prefix.
function prep(p) {
  return String(p)
    .replace(/^[\\/]{2}\?[\\/]UNC[\\/]/i, "\\\\")
    .replace(/^[\\/]{2}\?[\\/]/, "")
    .replace(/^\/([a-z])(?=\/|$)/i, (_, d) => `${d}:/`)
}

function judge(target, base, allow) {
  target = prep(target)
  const lexical = isAbsolute(target) || /^[a-z]:/i.test(target) || /^[\\/]{2}/.test(target)
    ? target : resolve(base, target)
  const candidates = [norm(resolve(lexical))]
  if (!classify(candidates[0])) candidates.push(norm(realOf(resolve(lexical))))
  for (const c of candidates) {
    if (allow.some((a) => within(c, a))) continue
    const why = classify(c)
    if (why) return { broad: !why.startsWith("tree:"), why: why.replace(/^tree:/, "") }
  }
  return null
}

function expandHome(v) {
  return String(v).replace(/^~(?=[\\/]|$)/, homedir())
}

// Absolute path tokens and the obvious home references in a shell command.
function shellPaths(cmd) {
  const out = []
  const re = /"([a-z]:[\\/][^"]*|\\\\[^"]+)"|'([a-z]:[\\/][^']*|\\\\[^']+)'|((?:[a-z]:[\\/]|\\\\|\/[a-z]\/)[^\s"'|;&<>`]*)/gi
  let m
  while ((m = re.exec(cmd))) out.push(m[1] || m[2] || m[3])
  if (/(?:^|[\s"'])[a-z]:(?=[\s"']|$)/i.test(cmd)) out.push(cmd.match(/(?:^|[\s"'])([a-z]:)(?=[\s"']|$)/i)[1] + "/")
  return out
}

function stringsOf(args) {
  const out = []
  const walk = (v, key) => {
    if (typeof v === "string") { if (PATH_KEYS.includes(key)) out.push(v) }
    else if (Array.isArray(v)) v.forEach((x) => walk(x, key))
    else if (v && typeof v === "object") for (const [k, x] of Object.entries(v)) walk(x, k)
  }
  walk(args ?? {}, "")
  return out
}

// Returns a refusal message, or null when the call may run.
// D152 (owner mandate PROTLIST): locations another project protects. The supervisor writes only salted hashes of the
// owner's lists (roots and markers) into NEXUS_PROTECTED_FILE; this plugin never sees the names, re-reads the file when
// it changes, and refuses a match with a message that names nothing. A configured file that cannot be read refuses
// every call (fail closed).
const PROTECTED_HIT = "NEXUS path boundary: this location is protected by the owner's list (another project's " +
  "data); refused. Do not search for it or work around it."
let protState = { mtime: -1, data: null, broken: false }

function tnorm(s) {
  return String(s).replace(/\\/g, "/").toLowerCase()
}

function protectedData() {
  const f = process.env.NEXUS_PROTECTED_FILE
  if (!f) return null
  try {
    const m = statSync(f).mtimeMs
    if (m !== protState.mtime) protState = { mtime: m, data: JSON.parse(readFileSync(f, "utf-8")), broken: false }
  } catch {
    protState = { mtime: -1, data: null, broken: true }
  }
  return protState
}

function protectedHit(texts, paths) {
  const st = protectedData()
  if (st === null) return null
  if (st.broken || !st.data) return "NEXUS path boundary: the owner's protected-locations list is unavailable; refused (fail closed)."
  const { salt, roots = [], markers = [], marker_lengths = [] } = st.data
  const hash = (s) => createHash("sha256").update(salt + "\n" + s, "utf8").digest("hex")
  const R = new Set(roots)
  const M = new Set(markers)
  const candidates = []
  for (const p of paths) {  // as written (.. resolved by the caller) and as the real long path (junctions, 8.3 names)
    candidates.push(p)
    try { const r = realOf(resolve(norm(p))); if (r) candidates.push(r) } catch { /* the written form is still checked */ }
  }
  for (const p of candidates) {
    let cur = norm(p)
    for (let guard = 0; cur && guard < 256; guard++) {
      if (R.has(hash(cur))) return PROTECTED_HIT
      if (/^[a-z]:\/$/.test(cur) || cur === "/") break
      const i = cur.lastIndexOf("/")
      if (i < 0) break
      cur = i <= 2 && /^[a-z]:/.test(cur) ? cur.slice(0, 2) + "/" : cur.slice(0, i)
    }
  }
  for (const raw of [...texts, ...candidates.map(norm)]) {  // raw text, and the resolved real paths
    const t = tnorm(raw)
    for (const L of marker_lengths) {
      for (let i = 0; i + L <= t.length; i++) if (M.has(hash(t.slice(i, i + L)))) return PROTECTED_HIT
    }
  }
  return null
}

function allStrings(v, out = []) {
  if (typeof v === "string") out.push(v)
  else if (Array.isArray(v)) v.forEach((x) => allStrings(x, out))
  else if (v && typeof v === "object") Object.values(v).forEach((x) => allStrings(x, out))
  return out
}

function decide(tool, args, directory) {
  const t = String(tool ?? "").toLowerCase()
  const recursive = RECURSIVE_TOOLS.has(t)
  const shell = SHELL_TOOLS.has(t)
  if (!recursive && !shell && !FILE_TOOLS.has(t)) return null
  const allow = allowList()
  const base = expandHome(directory || process.cwd())
  {  // D152: the owner's protected locations, before every other rule
    const a0 = args ?? {}
    const texts = allStrings(a0)
    const paths = [base]
    if (shell) {
      const cmd = String(a0.command ?? a0.cmd ?? "")
      for (const p of shellPaths(cmd)) paths.push(resolve(base, expandHome(p)))
      if (a0.workdir ?? a0.cwd) paths.push(resolve(base, expandHome(a0.workdir ?? a0.cwd)))
    } else {
      for (const p of stringsOf(a0)) paths.push(resolve(base, expandHome(p)))
    }
    const hit = protectedHit(texts, paths)
    if (hit) return hit
  }
  const session = judge(base, base, allow)
  if (session && session.broad) {
    return `NEXUS path boundary: this session's working directory is ${session.why}; open the project folder instead ` +
      `(no tool may run from a broad root).`
  }
  const a = args ?? {}
  if (shell) {
    const cmd = String(a.command ?? a.cmd ?? "")
    if (/(?:^|[\s;&|("'/\\])tailscale(?:\.exe)?(?=[\s"';&|)]|$)/i.test(cmd)) {
      return "NEXUS: agents may not run the tailscale CLI (D133); the owner configures Tailscale and NEXUS verifies it."
    }
    const wd = a.workdir ?? a.cwd
    const wdBase = wd ? resolve(base, expandHome(wd)) : base
    if (wd) {
      const w = judge(wdBase, base, allow)
      if (w && w.broad) return `NEXUS path boundary: shell working directory is ${w.why}; refused.`
      if (w) return `NEXUS path boundary: shell working directory is inside ${w.why}; refused.`
    }
    const isRecursive = RECURSIVE_SHELL.test(cmd)
    if (isRecursive && HOME_SHORTHAND.test(cmd)) {
      return "NEXUS path boundary: recursive command over the user profile; refused."
    }
    for (const p of shellPaths(cmd)) {
      const v = judge(p, wdBase, allow)
      if (!v) continue
      if (!v.broad) return `NEXUS path boundary: the command names a path inside ${v.why}; refused.`
      if (isRecursive) return `NEXUS path boundary: recursive command over ${v.why}; refused.`
    }
    if (isRecursive && /(?:^|[\s"'\\/])\.\.(?=[\\/\s"']|$)/.test(cmd)) {
      // A relative escape: judge the parent chain the command can reach.
      let up = wdBase
      for (const seg of cmd.match(/(?:\.\.[\\/]?)+/g) || []) {
        up = resolve(wdBase, seg)
        const v = judge(up, wdBase, allow)
        if (v && v.broad) return `NEXUS path boundary: recursive command escaping to ${v.why}; refused.`
      }
    }
    return null
  }
  let targets = stringsOf(a).map(expandHome)
  if (t === "glob" && typeof a.pattern === "string") {
    const pat = expandHome(a.pattern)
    const fixed = pat.split(/[\\/]/).filter((_, i, parts) => !parts.slice(0, i + 1).some((x) => /[*?[{]/.test(x)))
    if (isAbsolute(pat) || /^[a-z]:/i.test(pat) || pat.startsWith("..")) targets.push(fixed.join("/") || pat)
  }
  if (recursive && targets.length === 0) targets = [base]
  for (const p of targets) {
    const v = judge(p, base, allow)
    if (!v) continue
    if (!v.broad) return `NEXUS path boundary: ${t} targets a path inside ${v.why}; refused.`
    if (recursive) return `NEXUS path boundary: ${t} over ${v.why} is a recursive search of a broad root; refused.`
  }
  return null
}

export const NexusPathBoundary = async ({ directory }) => ({
  "tool.execute.before": async (input, output) => {
    let why
    try {
      why = decide(input?.tool, output?.args, directory)
    } catch (e) {
      why = `NEXUS path boundary: internal error (${e?.message ?? e}); refusing (fail closed).`
    }
    if (why) throw new Error(why)
  },
})
