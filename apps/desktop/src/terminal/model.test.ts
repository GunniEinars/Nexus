import { describe, expect, it } from "vitest";
import {
  bannerFor, endedLabel, hasNewline, pasteLineCount, sessionFromInfo, sessionFromOpen, sessionLabel,
} from "./model";

const opened = (profile: "owner" | "task-low", task: string | null) => ({
  session_id: "s1",
  profile,
  integrity: profile === "owner" ? ("medium" as const) : ("low" as const),
  cwd: "C:\\work",
  shell: "powershell.exe",
  project_id: "p1",
  task_id: task,
});

describe("terminal model", () => {
  it("labels every session with project, task or main, and profile", () => {
    expect(sessionLabel(sessionFromOpen(opened("owner", null)))).toBe("p1 · main · owner");
    expect(sessionLabel(sessionFromOpen(opened("task-low", "T2")))).toBe("p1 · T2 · task-low");
  });

  it("builds the owner banner from the open result, not from UI state", () => {
    expect(bannerFor(sessionFromOpen(opened("owner", null)))).toEqual({
      text: "OWNER TERMINAL · MEDIUM · NOT A SANDBOX", tone: "caution",
    });
    expect(bannerFor(sessionFromOpen(opened("task-low", "R4A")))).toEqual({
      text: "TASK SANDBOX · LOW · CLONE OF R4A", tone: "neutral",
    });
  });

  it("renders ended with a code and without one", () => {
    expect(endedLabel(sessionFromInfo({
      session_id: "s1", project_id: "p1", task_id: null, profile: "owner", integrity: "medium",
      started_utc: "t", state: "ended", exit_code: 0,
    }))).toBe("ended (exit 0)");
    expect(endedLabel(sessionFromInfo({
      session_id: "s1", project_id: "p1", task_id: null, profile: "owner", integrity: "medium",
      started_utc: "t", state: "ended", exit_code: null,
    }))).toBe("ended");
  });

  it("counts paste lines and detects newlines", () => {
    expect(hasNewline("one line")).toBe(false);
    expect(hasNewline("a\nb")).toBe(true);
    expect(hasNewline("a\rb")).toBe(true);
    expect(pasteLineCount("a\nb\nc")).toBe(3);
    expect(pasteLineCount("a\r\nb")).toBe(2);
    expect(pasteLineCount("one line")).toBe(1);
  });
});
