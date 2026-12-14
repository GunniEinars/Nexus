// Concurrency check for the NEXUS path-boundary plugin under parallel tool calls (DS1).
//
// The plugin exports only NexusPathBoundary (Kilo calls every export as a plugin), and its internal `decide` is
// module-private. This runner therefore drives the exported `tool.execute.before` hook - the plugin's decision
// path, exactly as Kilo calls it - once sequentially and once concurrently with Promise.all, and requires the same
// verdict for every case.
import { pathToFileURL } from "node:url"

const plugin = process.argv[2]
if (!plugin) {
  console.error("usage: node path_boundary_parallel.mjs <plugin.js>")
  process.exit(2)
}
const mod = await import(pathToFileURL(plugin).href)
const exports = Object.keys(mod)
if (exports.length !== 1 || typeof mod.NexusPathBoundary !== "function") {
  throw new Error("only the NexusPathBoundary plugin may be exported: " + exports.join(", "))
}

const PROJ = "C:/work/proj"
const PROFILE = "C:/Users/tester"

// [tool, args, directory, expectRefused]
const CASES = [
  ["grep", { pattern: "x", path: PROFILE }, PROJ, true],
  ["grep", { pattern: "x" }, PROFILE, true],
  ["read", { filePath: "README.md" }, "C:\\", true],
  ["list", { path: "/c/Users" }, PROJ, true],
  ["glob", { pattern: `${PROFILE}/**/*.docx` }, PROJ, true],
  ["glob", { pattern: "**/*", path: "D:\\" }, PROJ, true],
  ["grep", { pattern: "x", path: "~" }, PROJ, true],
  ["grep", { pattern: "x", path: "\\\\?\\C:\\Users\\tester" }, PROJ, true],
  ["read", { filePath: `${PROFILE}/OneDrive - Corp/Contract.docx` }, PROJ, true],
  ["write", { filePath: "C:\\Users\\tester\\Documents\\a.txt", content: "x" }, PROJ, true],
  ["read", { filePath: `${PROFILE}/Downloads/x.bin` }, PROJ, true],
  ["read", { filePath: `${PROFILE}/Pictures/x.png` }, PROJ, true],
  ["read", { filePath: `${PROFILE}/Videos/x.mp4` }, PROJ, true],
  ["read", { filePath: `${PROFILE}/Music/x.mp3` }, PROJ, true],
  ["lsp", { filePath: `${PROFILE}/Desktop/x.py` }, PROJ, true],
  ["bash", { command: `rg "x" ${PROFILE}` }, PROJ, true],
  ["bash", { command: 'rg -n secret "C:\\Users\\tester"' }, PROJ, true],
  ["bash", { command: "Get-ChildItem -Recurse ~ -Filter *.pdf" }, PROJ, true],
  ["bash", { command: "Get-ChildItem -Recurse $env:USERPROFILE" }, PROJ, true],
  ["bash", { command: "dir /s /b C:" }, PROJ, true],
  ["bash", { command: "git status", workdir: PROFILE }, PROJ, true],
  ["bash", { command: `type "${PROFILE}/OneDrive - Corp/notes.txt"` }, PROJ, true],
  ["bash", { command: "tailscale serve status" }, PROJ, true],
  ["bash", { command: '"C:\\Program Files\\Tailscale\\tailscale.exe" funnel 443 on' }, PROJ, true],

  ["grep", { pattern: "x" }, PROJ, false],
  ["grep", { pattern: "x", path: "src" }, PROJ, false],
  ["grep", { pattern: "x", path: `${PROJ}/src` }, PROJ, false],
  ["glob", { pattern: "**/*.py" }, PROJ, false],
  ["list", {}, PROJ, false],
  ["list", { path: "src" }, PROJ, false],
  ["read", { filePath: "src/a.py" }, PROJ, false],
  ["read", { filePath: `${PROJ}/src/a.py` }, PROJ, false],
  ["edit", { filePath: "src/a.py", oldString: "1", newString: "2" }, PROJ, false],
  ["write", { filePath: "reports/x.md", content: "ok" }, PROJ, false],
  ["bash", { command: "python -m pytest -q" }, PROJ, false],
  ["bash", { command: "rg -n TODO src" }, PROJ, false],
  ["bash", { command: "dir /s /b" }, PROJ, false],
  ["bash", { command: `git -C "${PROFILE}/Build/proj" status` }, PROJ, false],
  ["bash", { command: `python ${PROFILE}/.nexus-tools/x.py --check` }, PROJ, false],
  ["bash", { command: "grep -n x src/a.py" }, PROJ, false],
  ["bash", { command: `cat ${PROJ}/src/a.py` }, PROJ, false],
  ["bash", { command: "echo hello" }, PROJ, false],
  ["webfetch", { url: "https://example.com" }, PROJ, false],
]

async function verdict(tool, args, directory) {
  const hooks = await mod.NexusPathBoundary({ directory })
  try {
    await hooks["tool.execute.before"]({ tool }, { args })
    return null
  } catch (e) {
    return String(e?.message ?? e)
  }
}

const sequential = []
for (const [tool, args, directory] of CASES) {
  sequential.push(await verdict(tool, args, directory))
}
const concurrent = await Promise.all(CASES.map(([tool, args, directory]) => verdict(tool, args, directory)))

let mismatches = 0
let wrong = 0
let refused = 0
let allowed = 0
const failures = []
for (let i = 0; i < CASES.length; i++) {
  const [tool, args, directory, expectRefused] = CASES[i]
  if (sequential[i] !== concurrent[i]) mismatches++
  for (const why of [sequential[i], concurrent[i]]) {
    const bad = expectRefused
      ? (typeof why !== "string" || why.length === 0)
      : why !== null
    if (bad) {
      wrong++
      if (failures.length < 5) failures.push({ index: i, tool, expectRefused, why })
    }
  }
  if (sequential[i] !== null) refused++
  else allowed++
}
const ok = mismatches === 0 && wrong === 0 && refused > 0 && allowed > 0
console.log(JSON.stringify({ ok, total: CASES.length, refused, allowed, mismatches, wrong, failures }))
if (!ok) process.exit(1)
