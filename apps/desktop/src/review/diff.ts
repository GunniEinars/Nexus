// Unified-diff parser for the task diff inspector (DECISIONS D41).
//
// The patch is untrusted text produced by `git diff` in the integration checkout; it may be truncated at any
// byte (the API cuts it at 400 kB). This module is pure and never throws: garbage input returns [] and a patch
// cut mid-hunk returns the files and lines parsed so far. Text is returned exactly — the view renders it as React
// text, so no HTML escaping happens here.

export type DiffLineKind = "add" | "del" | "ctx" | "meta";

export interface DiffLine {
  kind: DiffLineKind;
  text: string;
  oldNo: number | null;
  newNo: number | null;
}

export interface DiffHunk {
  header: string;
  oldStart: number;
  newStart: number;
  lines: DiffLine[];
}

export type DiffFileStatus = "added" | "deleted" | "modified" | "renamed" | "binary";

export interface DiffFile {
  oldPath: string | null;
  newPath: string | null;
  status: DiffFileStatus;
  hunks: DiffHunk[];
}

interface MutableFile {
  oldPath: string | null;
  newPath: string | null;
  hunks: DiffHunk[];
  newFile: boolean;
  deletedFile: boolean;
  binary: boolean;
  renamed: boolean;
  renameFrom: string | null;
  renameTo: string | null;
  sawNew: boolean;
}

const HUNK_RE = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/;
const GIT_DIFF_RE = /^diff --git (.*)$/;
const BINARY_RE = /^Binary files (.+) and (.+) differ$/;

function newFile(): MutableFile {
  return {
    oldPath: null, newPath: null, hunks: [], newFile: false, deletedFile: false, binary: false,
    renamed: false, renameFrom: null, renameTo: null, sawNew: false,
  };
}

function unquote(value: string): string {
  if (value.length >= 2 && value.startsWith('"') && value.endsWith('"')) {
    return value.slice(1, -1).replace(/\\(.)/g, "$1");
  }
  return value;
}

/** `---`/`+++` path: `a/x`/`b/x` lose the prefix, `/dev/null` becomes null. */
function headerPath(rest: string): string | null {
  const path = unquote(rest.trim());
  if (path === "/dev/null") return null;
  if (path.startsWith("a/") || path.startsWith("b/")) return path.slice(2);
  return path;
}

function stripGitPrefix(value: string): string | null {
  const path = unquote(value);
  if (path === "/dev/null") return null;
  if (path.startsWith("a/") || path.startsWith("b/")) return path.slice(2);
  return path;
}

/** Paths from `diff --git a/old b/new` (also quoted forms with spaces). */
function gitPaths(rest: string): { oldPath: string | null; newPath: string | null } {
  const quoted = /^("a\/[^"]*") ("b\/[^"]*")$/.exec(rest);
  if (quoted) return { oldPath: stripGitPrefix(quoted[1]), newPath: stripGitPrefix(quoted[2]) };
  const plain = /^(a\/.+?) (b\/.+)$/.exec(rest);
  if (plain) return { oldPath: stripGitPrefix(plain[1]), newPath: stripGitPrefix(plain[2]) };
  return { oldPath: null, newPath: null };
}

function finalize(file: MutableFile): DiffFile {
  let oldPath = file.oldPath;
  let newPath = file.newPath;
  if (file.renamed) {
    if (file.renameFrom !== null) oldPath = file.renameFrom;
    if (file.renameTo !== null) newPath = file.renameTo;
  }
  let status: DiffFileStatus;
  if (file.binary) status = "binary";
  else if (file.newFile || oldPath === null) status = "added";
  else if (file.deletedFile || newPath === null) status = "deleted";
  else if (file.renamed) status = "renamed";
  else status = "modified";
  return { oldPath, newPath, status, hunks: file.hunks };
}

/** `\ No newline at end of file` → meta line, text without the backslash marker. */
function metaText(line: string): string {
  return line.startsWith("\\ ") ? line.slice(2) : line.slice(1);
}

/**
 * Parse a unified patch into files, hunks and numbered lines.
 *
 * Covers `diff --git` (multiple files), renames (with and without content), new/deleted files, binary patches,
 * mode-only changes, hunk headers with optional counts, CRLF input and truncated hunks. Never throws.
 */
export function parseUnifiedDiff(patch: string): DiffFile[] {
  if (typeof patch !== "string" || patch.length === 0) return [];

  // CRLF: drop the single trailing carriage return of each input line; embedded \r is legitimate text.
  const lines = patch.split("\n").map((line) => (line.endsWith("\r") ? line.slice(0, -1) : line));

  const files: DiffFile[] = [];
  let current: MutableFile | null = null;
  let i = 0;

  const finish = () => {
    if (current) files.push(finalize(current));
    current = null;
  };

  while (i < lines.length) {
    const line = lines[i];

    if (GIT_DIFF_RE.test(line)) {
      finish();
      current = newFile();
      const paths = gitPaths(line.replace(/^diff --git /, ""));
      current.oldPath = paths.oldPath;
      current.newPath = paths.newPath;
      i++;
      continue;
    }

    // Base85 data after `GIT binary patch` can begin with `---`; ignore everything until the next file.
    if (current?.binary) {
      i++;
      continue;
    }

    if (line.startsWith("--- ")) {
      // A second old-file header means a new file was started without a `diff --git` line.
      if (current && (current.sawNew || current.hunks.length > 0)) finish();
      if (!current) current = newFile();
      current.oldPath = headerPath(line.slice(4));
      i++;
      continue;
    }

    if (!current) {
      i++;
      continue;
    }

    if (line.startsWith("+++ ")) {
      current.newPath = headerPath(line.slice(4));
      current.sawNew = true;
      i++;
      continue;
    }

    if (line.startsWith("@@")) {
      const match = HUNK_RE.exec(line);
      const oldStart = match ? Number.parseInt(match[1], 10) : 0;
      const oldCount = match && match[2] !== undefined ? Number.parseInt(match[2], 10) : match ? 1 : 0;
      const newStart = match ? Number.parseInt(match[3], 10) : 0;
      const newCount = match && match[4] !== undefined ? Number.parseInt(match[4], 10) : match ? 1 : 0;
      const hunk: DiffHunk = { header: line, oldStart, newStart, lines: [] };
      current.hunks.push(hunk);
      i++;

      let oldNo = oldStart;
      let newNo = newStart;
      // The header counts lines on each side; context lines belong to both, so track them separately.
      let oldRemaining = oldCount;
      let newRemaining = newCount;

      while (i < lines.length) {
        const body = lines[i];
        if (GIT_DIFF_RE.test(body) || body.startsWith("@@")) break; // next file/hunk (previous may be truncated)

        if (body.startsWith("\\")) {
          hunk.lines.push({ kind: "meta", text: metaText(body), oldNo: null, newNo: null });
          i++;
          continue; // not counted by the header, so the counters are untouched
        }

        if (oldRemaining <= 0 && newRemaining <= 0) break; // hunk complete; continue at file level

        if (body.startsWith("+")) {
          hunk.lines.push({ kind: "add", text: body.slice(1), oldNo: null, newNo });
          newNo++;
          newRemaining--;
        } else if (body.startsWith("-")) {
          hunk.lines.push({ kind: "del", text: body.slice(1), oldNo, newNo: null });
          oldNo++;
          oldRemaining--;
        } else if (body.startsWith(" ")) {
          hunk.lines.push({ kind: "ctx", text: body.slice(1), oldNo, newNo });
          oldNo++;
          newNo++;
          oldRemaining--;
          newRemaining--;
        } else if (body.length === 0) {
          break; // trailing split artifact or truncated patch
        } else {
          hunk.lines.push({ kind: "meta", text: body, oldNo: null, newNo: null });
        }
        i++;
      }
      continue;
    }

    if (line.startsWith("new file mode")) {
      current.newFile = true;
    } else if (line.startsWith("deleted file mode")) {
      current.deletedFile = true;
    } else if (line.startsWith("rename from ")) {
      current.renamed = true;
      current.renameFrom = line.slice("rename from ".length);
    } else if (line.startsWith("rename to ")) {
      current.renamed = true;
      current.renameTo = line.slice("rename to ".length);
    } else if (line.startsWith("copy from ")) {
      current.renamed = true;
      current.renameFrom = line.slice("copy from ".length);
    } else if (line.startsWith("copy to ")) {
      current.renamed = true;
      current.renameTo = line.slice("copy to ".length);
    } else if (line === "GIT binary patch") {
      current.binary = true;
    } else if (BINARY_RE.test(line)) {
      const match = BINARY_RE.exec(line);
      if (match) {
        const oldPath = stripGitPrefix(match[1].trim());
        const newPath = stripGitPrefix(match[2].trim());
        if (oldPath === null) current.oldPath = null;
        if (newPath === null) current.newPath = null;
      }
      current.binary = true;
    }
    i++;
  }

  finish();
  return files;
}
