// Pure terminal view model: session attribution, the permanent banner, ended text and paste line counting.
// No React and no I/O, so the rules are unit-testable without a terminal renderer.
import type { TerminalIntegrity, TerminalOpened, TerminalProfile, TerminalSessionInfo } from "./bridge";

export interface TerminalSession {
  session_id: string;
  project_id: string;
  task_id: string | null;
  profile: TerminalProfile;
  integrity: TerminalIntegrity;
  cwd?: string;
  shell?: string;
  started_utc?: string | null;
  state: "running" | "closing" | "ended";
  exit_code: number | null;
  /** Untrusted short code/text from an `error` event, rendered as React text only. */
  detail?: string | null;
}

export function sessionFromOpen(opened: TerminalOpened): TerminalSession {
  return {
    session_id: opened.session_id,
    project_id: opened.project_id,
    task_id: opened.task_id,
    profile: opened.profile,
    integrity: opened.integrity,
    cwd: opened.cwd,
    shell: opened.shell,
    state: "running",
    exit_code: null,
    detail: null,
  };
}

export function sessionFromInfo(info: TerminalSessionInfo): TerminalSession {
  return {
    session_id: info.session_id,
    project_id: info.project_id,
    task_id: info.task_id,
    profile: info.profile,
    integrity: info.integrity,
    started_utc: info.started_utc,
    state: info.state,
    exit_code: info.exit_code,
    detail: null,
  };
}

/** Attribution is always visible: project · task|main · profile. */
export function sessionLabel(session: Pick<TerminalSession, "project_id" | "task_id" | "profile">): string {
  return `${session.project_id} · ${session.task_id ?? "main"} · ${session.profile}`;
}

export type BannerTone = "caution" | "neutral";

/**
 * The permanent banner is built from the open result's profile/integrity, never from the form's selection.
 * Owner sessions are the owner's own Medium authority; task sessions are a Low clone of one task.
 */
export function bannerFor(session: Pick<TerminalSession, "profile" | "integrity" | "task_id">): { text: string; tone: BannerTone } {
  if (session.profile === "owner") {
    return { text: `OWNER TERMINAL · ${session.integrity.toUpperCase()} · NOT A SANDBOX`, tone: "caution" };
  }
  return { text: `TASK SANDBOX · ${session.integrity.toUpperCase()} · CLONE OF ${session.task_id ?? "unknown"}`, tone: "neutral" };
}

/** `ended (exit N)` when a code was reported, otherwise plain `ended`. */
export function endedLabel(session: Pick<TerminalSession, "exit_code">): string {
  return session.exit_code === null || session.exit_code === undefined ? "ended" : `ended (exit ${session.exit_code})`;
}

export function hasNewline(text: string): boolean {
  return text.includes("\n") || text.includes("\r");
}

/** One line of text counts once; a trailing newline adds the final empty line. */
export function pasteLineCount(text: string): number {
  return text.split(/\r\n|\r|\n/).length;
}
