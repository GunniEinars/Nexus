// R14B: the checkpoints panel. The reads and writes go through the existing FakeBridge; an older API without the
// route resolves to null, a refusal keeps its stable checkpoints.py code, and no data value is ever rendered as HTML.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { CheckpointRecord, CheckpointsInfo } from "../api/types";
import {
  CHECKPOINTS_UNAVAILABLE, CheckpointsPanel, REFUSAL_TEXT, RESTORE_FORK_UNAVAILABLE, refusalText,
} from "./CheckpointsPanel";

const PROJECT = "proj-alpha";
const TASK = "T-1";
const KEY = `${PROJECT}:${TASK}`;

function record(id: string, over: Partial<CheckpointRecord> = {}): CheckpointRecord {
  return {
    checkpoint_id: id,
    task_id: TASK,
    harness: "kilo",
    session_id: "session-1",
    state: "valid",
    label: id.toLowerCase(),
    created_utc: "2026-12-07T01:00:00.000Z",
    git: { head: "0123456789abcdef0123456789abcdef01234567", branch: "r14b" },
    transcript: { support: "supported", kind: "kilo-sqlite" },
    ...over,
  };
}

function bridgeWith(info: CheckpointsInfo | null): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, checkpointsInfo: { [KEY]: info } });
}

function renderPanel(bridge: FakeBridge) {
  return render(<CheckpointsPanel bridge={bridge} projectId={PROJECT} taskId={TASK} />);
}

function checkpointRows(): HTMLElement[] {
  return within(screen.getByRole("table", { name: "Checkpoints" })).getAllByRole("row").slice(1);
}

afterEach(cleanup);

describe("CheckpointsPanel", () => {
  it("lists checkpoints newest first with state, label, head and transcript support", async () => {
    const older = record("CKPT-old", { label: "older anchor", created_utc: "2026-12-06T00:00:00.000Z" });
    const newer = record("CKPT-new", {
      label: "newer anchor",
      created_utc: "2026-12-07T02:00:00.000Z",
      state: "degraded",
      git: { head: "fedcba9876543210fedcba9876543210fedcba98", branch: "r14b" },
      transcript: { support: "partial", kind: "claude-jsonl" },
    });
    renderPanel(bridgeWith({ checkpoints: [older, newer], support: { kilo: "supported" } }));

    await screen.findByRole("table", { name: "Checkpoints" });
    const rows = checkpointRows();
    expect(rows[0].getAttribute("data-checkpoint-id")).toBe("CKPT-new");
    expect(rows[1].getAttribute("data-checkpoint-id")).toBe("CKPT-old");

    expect(rows[0].textContent).toContain("newer anchor");
    expect(rows[0].textContent).toContain("degraded");
    expect(rows[0].textContent).toContain("fedcba987654");
    expect(rows[0].textContent).toContain("partial");
    expect(rows[0].textContent).toContain("claude-jsonl");
    expect(rows[1].textContent).toContain("older anchor");

    // Per-harness support and the explicit restore/fork limitation.
    const support = screen.getByRole("table", { name: "Checkpoint harness support" });
    expect(within(support).getByText("kilo")).toBeTruthy();
    expect(within(support).getByText("supported")).toBeTruthy();
    expect(screen.getByText(RESTORE_FORK_UNAVAILABLE)).toBeTruthy();
  });

  it("creates a checkpoint with the typed label and refreshes the list", async () => {
    const bridge = bridgeWith({ checkpoints: [record("CKPT-1")], support: { kilo: "supported" } });
    renderPanel(bridge);

    const input = await screen.findByLabelText("Label");
    fireEvent.change(input, { target: { value: "before refactor" } });
    fireEvent.click(screen.getByRole("button", { name: "Create checkpoint" }));

    expect(await screen.findByText(/Checkpoint created: CKPT-test-001/)).toBeTruthy();
    await waitFor(() => expect(screen.getByText("before refactor")).toBeTruthy());
    expect(bridge.checkpointCalls).toEqual([{ projectId: PROJECT, taskId: TASK, label: "before refactor" }]);
  });

  it.each(Object.entries(REFUSAL_TEXT))("shows human text for the %s refusal", async (code, expected) => {
    const bridge = bridgeWith({ checkpoints: [record("CKPT-1")], support: { kilo: "supported" } });
    bridge.checkpointResults.push({ outcome: "refused", code, message: "server detail" });
    renderPanel(bridge);

    fireEvent.change(await screen.findByLabelText("Label"), { target: { value: "anchor" } });
    fireEvent.click(screen.getByRole("button", { name: "Create checkpoint" }));

    expect(await screen.findByText(expected)).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toBe(expected);
    expect(refusalText(code, "server detail")).toBe(expected);
  });

  it("names an unknown refusal code instead of guessing a cause", () => {
    expect(refusalText("future_code", "because")).toBe("Checkpoint refused (future_code): because");
    expect(refusalText("future_code")).toBe("Checkpoint refused (future_code).");
  });

  it("disables creation and explains why when the task's harness is unsupported", async () => {
    renderPanel(bridgeWith({
      checkpoints: [record("CKPT-1", { harness: "codex" })],
      support: { codex: "unsupported", kilo: "supported" },
    }));

    await screen.findByRole("table", { name: "Checkpoints" });
    const support = screen.getByRole("table", { name: "Checkpoint harness support" });
    expect(within(support).getByText("codex")).toBeTruthy();
    expect(within(support).getByText("unsupported")).toBeTruthy();

    const button = screen.getByRole("button", { name: "Create checkpoint" }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    expect(screen.getByText(/Create checkpoint is disabled: the codex harness is unsupported/)).toBeTruthy();
  });

  it("shows checkpoints not available on an older API (404 resolves to null)", async () => {
    renderPanel(new FakeBridge({ projects: [], snapshots: {}, events: {} }));

    expect(await screen.findByText(CHECKPOINTS_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("table", { name: "Checkpoints" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Create checkpoint" })).toBeNull();
  });

  it("renders a failed read without crashing", async () => {
    const bridge = bridgeWith({ checkpoints: [], support: {} });
    bridge.checkpoints = async () => { throw new Error("HTTP 500: boom"); };
    renderPanel(bridge);

    expect(await screen.findByRole("alert")).toHaveProperty("textContent", "Error: HTTP 500: boom");
  });

  it("renders hostile label and harness text as text, never as HTML", async () => {
    const hostile = '<img src="x" onerror="alert(1)">';
    renderPanel(bridgeWith({
      checkpoints: [record("CKPT-x", { label: hostile, harness: hostile })],
      support: { [hostile]: "supported" },
    }));

    await screen.findByRole("table", { name: "Checkpoints" });
    // The label is in the checkpoint row; the harness appears in both the support map and the row.
    expect(screen.getAllByText(hostile).length).toBeGreaterThan(0);
    expect(document.querySelector("img")).toBeNull();
  });
});
