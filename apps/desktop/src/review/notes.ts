// Owner review notes (mission W1, task W1-B; mandate 2026-12-05-W1).
//
// The owner attaches line-level notes to a task diff and sends them to the principal as ONE owner_message.
// This module is the pure model: it validates the notes and renders one deterministic Markdown message that the
// principal reads as plain text. No Date, no randomness, no I/O — the call is reproducible.
//
// The message is plain text: task, branch, paths, code and owner text are copied verbatim (no HTML escaping and no
// Markdown injection is attempted). Backticks inside code lines and paths are handled so the rendered Markdown keeps
// the original text intact.

export interface ReviewNote {
  id: string;
  path: string;
  side: "new" | "old";
  line: number;
  code: string;
  text: string;
}

/** The server-side owner_message text limit (MAX_TEXT in src/command_center/commands.py). */
export const OWNER_MESSAGE_LIMIT = 20000;

const SEPARATOR = "\n\n";
const CLOSING = "Please decide the correction (continue the task, or explain why not).";
const TRUNCATED_MARKER = "[truncated]";

/** Longest run of consecutive backticks in `value` (0 when there is none). */
function longestBacktickRun(value: string): number {
  let longest = 0;
  const runs = value.match(/`+/g);
  if (runs) {
    for (const run of runs) {
      if (run.length > longest) longest = run.length;
    }
  }
  return longest;
}

/**
 * Inline code span that survives backticks in `value`: the delimiter is longer than any backtick run and, when a
 * longer delimiter is needed, the content is padded with spaces (CommonMark strips one space at each end).
 */
function inlineCode(value: string): string {
  const longest = longestBacktickRun(value);
  const delimiter = "`".repeat(Math.max(1, longest + 1));
  const content = longest > 0 ? ` ${value} ` : value;
  return `${delimiter}${content}${delimiter}`;
}

/** Fenced code block whose fence is longer than any backtick run inside the quoted line (at least three). */
function codeFence(code: string): string {
  const fence = "`".repeat(Math.max(3, longestBacktickRun(code) + 1));
  return `${fence}\n${code}\n${fence}`;
}

function renderNote(note: ReviewNote): string {
  const reference = `${inlineCode(`${note.path}:${note.line}`)} (${note.side} side)`;
  return `${reference}${SEPARATOR}${codeFence(note.code)}${SEPARATOR}${note.text}`;
}

/** Sections for an already-sorted note list: `### <path>` then its notes in order. */
function renderSections(notes: ReviewNote[]): string[] {
  const sections: string[] = [];
  let index = 0;
  while (index < notes.length) {
    const path = notes[index].path;
    sections.push(`### ${path}`);
    while (index < notes.length && notes[index].path === path) {
      sections.push(renderNote(notes[index]));
      index += 1;
    }
  }
  return sections;
}

function truncationMarker(count: number): string {
  return `… ${count} more notes not included (message limit ${OWNER_MESSAGE_LIMIT} characters).`;
}

function assemble(header: string, body: string[], remaining: number, closing: string): string {
  const parts = [header, ...body];
  if (remaining > 0) parts.push(truncationMarker(remaining));
  parts.push(closing);
  return parts.join(SEPARATOR);
}

function compareStrings(a: string, b: string): number {
  if (a === b) return 0;
  return a < b ? -1 : 1;
}

/**
 * Total order for notes: path, then line, then side (`old` before `new`), then id. `code` and `text` are final
 * tie-breakers so the order stays total even when two notes share every other field (which keeps the output
 * independent of the input array's order).
 */
function compareNotes(a: ReviewNote, b: ReviewNote): number {
  return (
    compareStrings(a.path, b.path) ||
    a.line - b.line ||
    compareStrings(a.side === "old" ? "0" : "1", b.side === "old" ? "0" : "1") ||
    compareStrings(a.id, b.id) ||
    compareStrings(a.code, b.code) ||
    compareStrings(a.text, b.text)
  );
}

function validate(notes: ReviewNote[]): void {
  if (notes.length === 0) {
    throw new Error("Cannot compose review notes: no notes were provided");
  }
  for (const note of notes) {
    if (!Number.isInteger(note.line) || note.line <= 0) {
      throw new Error(
        `Review note ${note.id} (${note.path}) has invalid line ${String(note.line)}; expected a positive integer`,
      );
    }
    if (note.text.trim().length === 0) {
      throw new Error(`Review note ${note.id} (${note.path}:${note.line}) has empty text`);
    }
  }
}

function heading(task: string, branch: string, head: string | null): string {
  return `## Owner review notes for task ${task} (branch ${branch}, head ${head === null ? "unknown" : head})`;
}

/**
 * Compose the single owner_message that carries every review note to the principal.
 *
 * Deterministic and pure. Throws for an empty note list, a non-positive/non-integer line, or empty note text. The
 * result is always at most `OWNER_MESSAGE_LIMIT` characters: whole notes are included in order while they fit, the
 * remainder is summarised by a marker, and the closing request is always present. A first note that cannot fit even
 * by itself is cut with `[truncated]`.
 */
export function composeNotesMessage(
  task: string,
  branch: string,
  head: string | null,
  notes: ReviewNote[],
): string {
  validate(notes);

  const sorted = notes.slice().sort(compareNotes);
  let header = heading(task, branch, head);
  const closing = CLOSING;

  // Keep the header small enough that the truncation marker and the closing line always fit.
  const minimal = () => assemble(header, [], sorted.length, closing);
  if (minimal().length > OWNER_MESSAGE_LIMIT) {
    const overflow = minimal().length - OWNER_MESSAGE_LIMIT;
    const allowed = Math.max(0, header.length - overflow - TRUNCATED_MARKER.length);
    const prefix = "## ";
    if (allowed > prefix.length) {
      header = `${prefix}${header.slice(prefix.length, allowed)}${TRUNCATED_MARKER}`;
    } else {
      header = `${prefix}${TRUNCATED_MARKER}`;
    }
  }

  const full = assemble(header, renderSections(sorted), 0, closing);
  if (full.length <= OWNER_MESSAGE_LIMIT) return full;

  // Include whole notes in order while the result (with a marker for the rest) stays inside the cap.
  let included = 0;
  for (let count = 1; count < sorted.length; count += 1) {
    const candidate = assemble(header, renderSections(sorted.slice(0, count)), sorted.length - count, closing);
    if (candidate.length <= OWNER_MESSAGE_LIMIT) {
      included = count;
    } else {
      break;
    }
  }

  if (included > 0) {
    return assemble(header, renderSections(sorted.slice(0, included)), sorted.length - included, closing);
  }

  // Nothing fits whole. The first note is too long by itself: cut it, then mark the ones after it.
  const first = sorted[0];
  const remaining = sorted.length - 1;
  const marker = remaining > 0 ? truncationMarker(remaining) : null;

  const fixedParts = [header, `### ${first.path}`];
  if (marker !== null) fixedParts.push(marker);
  fixedParts.push(closing);
  const fixedLength = fixedParts.join(SEPARATOR).length;
  const available = OWNER_MESSAGE_LIMIT - fixedLength - SEPARATOR.length;

  const fullBlock = renderNote(first);
  let block: string;
  if (available >= fullBlock.length) {
    block = fullBlock;
  } else if (available >= TRUNCATED_MARKER.length) {
    block = fullBlock.slice(0, available - TRUNCATED_MARKER.length) + TRUNCATED_MARKER;
  } else if (available > 0) {
    block = TRUNCATED_MARKER.slice(0, available);
  } else {
    // Pathological: even the path heading leaves no room. Fall back to a marker-only message.
    return assemble(header, [], sorted.length, closing);
  }

  const parts = [header, `### ${first.path}`, block];
  if (marker !== null) parts.push(marker);
  parts.push(closing);
  return parts.join(SEPARATOR);
}
