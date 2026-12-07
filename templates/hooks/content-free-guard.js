// Content-free probe guard for Kilo sessions (installation template).
// Install: copy to ~/.config/kilo/plugin/content-free-guard.js (user-space; no admin rights needed).
// Delegates every decision to <Command Center>/privacy/content_free.py so Claude Code and Kilo enforce one
// rule set:
//   before: a call touching a protected location is refused unless it is a single
//           `python <privacy>/content_free.py run -- ...` invocation;
//   after:  output of any call whose arguments (or output) touch a protected location is sanitized again
//           before it reaches the model (defence in depth).
// On load it writes ~/.config/kilo/content-free-guard.loaded (timestamp only); the supervisor's run records
// report whether that marker advanced during a worker run (guard_loaded_advanced).
import { existsSync, readFileSync, writeFileSync } from "node:fs"
import { homedir } from "node:os"
import { join } from "node:path"

// Replace with the absolute path of privacy/content_free.py, or write that path into
// ~/.config/kilo/content-free-guard.path (the pointer file wins, so a review checkout can be used without
// editing this file).
const DEFAULT_SCRIPT = "<ABSOLUTE PATH TO>/privacy/content_free.py"
const SCRIPT_POINTER = join(homedir(), ".config", "kilo", "content-free-guard.path")
// Interpreter used for the guard. D114 (2026-12-07 incident): a bare `python` resolved to a broken Microsoft Store
// alias after a Store update, the guard became "unavailable", and listing tools ran unchecked. An explicit interpreter
// is preferred: ADCC_GUARD_PYTHON, else the NEXUS dedicated runtime, else `python` on PATH.
const DEDICATED_PYTHON = join(homedir(), ".nexus-tools", "python", "3.14.10", "python.exe")
const PYTHON = process.env.ADCC_GUARD_PYTHON || (existsSync(DEDICATED_PYTHON) ? DEDICATED_PYTHON : "python")

function activeScript() {
  try {
    const override = readFileSync(SCRIPT_POINTER, "utf-8").trim()
    if (override) return override
  } catch {}
  return DEFAULT_SCRIPT
}

function norm(s) {
  return s.replace(/\\\\/g, "/").replace(/\\/g, "/").toLowerCase()
}

function py(mode, input) {
  const proc = Bun.spawnSync([PYTHON, activeScript(), mode], {
    stdin: Buffer.from(input, "utf-8"),
    env: { ...process.env, PYTHONIOENCODING: "utf-8" },
    // No console window per shell call.
    windowsHide: true,
  })
  if (proc.exitCode !== 0) throw new Error(`content_free.py ${mode} exit ${proc.exitCode}`)
  return proc.stdout.toString("utf-8")
}

// Markers come from the guard configuration (protected_roots.json) so they are not duplicated here.
// If they cannot be loaded, MARKERS stays null and EVERY call is treated as protected-looking: it goes to
// check-json, and if that is unavailable too the call is refused (fail closed, as with the source plugin's
// hardcoded list).
let MARKERS = null
try {
  const loaded = JSON.parse(py("markers", ""))
  if (Array.isArray(loaded)) MARKERS = loaded
} catch {}

// Every shell call goes to content_free.py check-json: a protected path can be assembled from quoted pieces
// ('...part1' + 'part2'), which a substring pre-filter here cannot see; the Python check joins such pieces.
const SHELL_TOOLS = new Set(["bash", "powershell", "shell"])
// D114: listing tools always go to check-json, so a recursive search of a user folder is judged by the shared rules
// even when its path carries no marker (the filesystem boundary itself is nexus-path-boundary.js, which needs no Python).
const LISTING_TOOLS = new Set(["grep", "glob", "list", "codesearch"])

function needsCheck(tool, args) {
  if (SHELL_TOOLS.has(String(tool ?? "").toLowerCase())) return true
  if (LISTING_TOOLS.has(String(tool ?? "").toLowerCase())) return true
  if (MARKERS === null) return true
  const t = norm(JSON.stringify(args ?? {}))
  if (MARKERS.some((m) => t.includes(m))) return true
  if (/\.(py|ps1|sh|bat|cmd)\b/.test(t)) return true
  if (/\.(pdf|dwg|dxf|docx|xlsx|xlsm|doc|xls|ifc)\b/.test(t) && tool !== "bash") return true
  return false
}

function touchesMarker(args) {
  if (MARKERS === null) return true
  const t = norm(JSON.stringify(args ?? {}))
  return MARKERS.some((m) => t.includes(m))
}

export const ContentFreeGuard = async ({ directory }) => {
  try {
    writeFileSync(join(homedir(), ".config", "kilo", "content-free-guard.loaded"), new Date().toISOString())
  } catch {}
  return {
    "tool.execute.before": async (input, output) => {
      if (!needsCheck(input.tool, output.args)) return
      let verdict
      try {
        verdict = JSON.parse(py("check-json", JSON.stringify({ tool: input.tool, args: output.args, cwd: directory })))
      } catch (e) {
        // Fail closed: if the shared Python rules are unavailable, a shell call (or a call that names a
        // protected marker) is refused, not allowed.
        const t = String(input.tool ?? "").toLowerCase()
        if (SHELL_TOOLS.has(t) || LISTING_TOOLS.has(t) || touchesMarker(output.args)) {
          throw new Error("CONTENT-FREE GUARD unavailable; refusing a shell, listing or protected-looking call. " +
            "This is a host configuration problem: do not search the filesystem for this message; stop and report it.")
        }
        return
      }
      if (!verdict.allow) throw new Error(verdict.reason)
    },
    "tool.execute.after": async (input, output) => {
      // Also sanitize when the OUTPUT names a protected location (e.g. a directory listing printing full
      // paths), however the call reached it.
      const outText = norm(String(output.output ?? ""))
      const outputTouches = MARKERS === null || MARKERS.some((m) => outText.includes(m))
      if (!touchesMarker(input.args) && !outputTouches) return
      try {
        output.output = py("filter", String(output.output ?? ""))
      } catch {
        output.output = "[content_free: output withheld - sanitizer unavailable]"
      }
    },
  }
}
