import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { GoalDraft } from "./model";
import type { TaskView } from "../api/types";
import { GoalForm } from "./GoalForm";

const T1: TaskView = {
  id: "T1", state: "READY", attempts: 0, branch: null, base: "main", worktree: null, depends_on: [], priority: 50,
  model: null, session_id: null, started: null, write_scope: null,
};
const T2: TaskView = { ...T1, id: "T2", state: "MERGED", priority: 60 };

function renderForm(onSubmit: (draft: GoalDraft) => Promise<void> | void = vi.fn(async () => {}), busy = false) {
  return render(<GoalForm tasks={[T1, T2]} onSubmit={onSubmit} busy={busy} />);
}

function fillBasics() {
  fireEvent.change(screen.getByLabelText("Title"), { target: { value: "Ship the goal" } });
  fireEvent.change(screen.getByLabelText("Outcome"), { target: { value: "The outcome is real" } });
}

function addCriterion() {
  fireEvent.click(screen.getByRole("button", { name: "Add criterion" }));
}

function setKind(value: "task_merged" | "artifact" | "verify_command" | "owner_review") {
  fireEvent.change(screen.getByLabelText("Criterion 1 kind"), { target: { value } });
}

afterEach(() => cleanup());

describe("GoalForm", () => {
  it("disables Create goal on an empty form and enables it once the draft is valid (D26 legitimate path)", () => {
    renderForm();
    const submit = screen.getByRole("button", { name: "Create goal" }) as HTMLButtonElement;
    expect(submit.disabled).toBe(true);
    expect(screen.queryByText(/a goal needs at least one criterion/)).toBeNull();   // pristine: no error list (native check)

    fillBasics();
    addCriterion();
    fireEvent.change(screen.getByLabelText("Criterion 1 task"), { target: { value: "T1" } });

    expect((screen.getByRole("button", { name: "Create goal" }) as HTMLButtonElement).disabled).toBe(false);
    expect(screen.queryByRole("list", { name: "Goal form errors" })).toBeNull();
  });

  it("builds a task_merged criterion from the task select", async () => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
    renderForm(onSubmit);
    fillBasics();
    addCriterion();
    setKind("task_merged");
    fireEvent.change(screen.getByLabelText("Criterion 1 task"), { target: { value: "T2" } });
    fireEvent.click(screen.getByRole("button", { name: "Create goal" }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({
      title: "Ship the goal", outcome: "The outcome is real", level: "mission",
      criteria: [{ kind: "task_merged", spec: { task: "T2" } }],
    }));
  });

  it("builds an artifact criterion with path and optional sha256", async () => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
    const sha = "b".repeat(64);
    renderForm(onSubmit);
    fillBasics();
    addCriterion();
    setKind("artifact");
    fireEvent.change(screen.getByLabelText("Criterion 1 path"), { target: { value: "dist/app.zip" } });
    fireEvent.change(screen.getByLabelText("Criterion 1 sha256"), { target: { value: sha } });
    fireEvent.click(screen.getByRole("button", { name: "Create goal" }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({
      title: "Ship the goal", outcome: "The outcome is real", level: "mission",
      criteria: [{ kind: "artifact", spec: { path: "dist/app.zip", sha256: sha } }],
    }));
  });

  it("builds a verify_command criterion and shows the allow-list hint", async () => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
    renderForm(onSubmit);
    fillBasics();
    addCriterion();
    setKind("verify_command");
    expect(screen.getByText("Must be a verification in the owner's allow-list (Settings)")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Criterion 1 verification name"), { target: { value: "pytest" } });
    fireEvent.click(screen.getByRole("button", { name: "Create goal" }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({
      title: "Ship the goal", outcome: "The outcome is real", level: "mission",
      criteria: [{ kind: "verify_command", spec: { name: "pytest" } }],
    }));
  });

  it("builds an owner_review criterion from the question", async () => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
    renderForm(onSubmit);
    fillBasics();
    addCriterion();
    setKind("owner_review");
    fireEvent.change(screen.getByLabelText("Criterion 1 question"), { target: { value: "Is it good enough?" } });
    fireEvent.click(screen.getByRole("button", { name: "Create goal" }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({
      title: "Ship the goal", outcome: "The outcome is real", level: "mission",
      criteria: [{ kind: "owner_review", spec: { question: "Is it good enough?" } }],
    }));
  });

  it("rejects artifact paths outside the repository and blocks submit", () => {
    renderForm();
    fillBasics();
    addCriterion();
    setKind("artifact");

    fireEvent.change(screen.getByLabelText("Criterion 1 path"), { target: { value: "../x" } });
    expect(screen.getByText(/artifact needs a relative spec.path/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Create goal" }) as HTMLButtonElement).disabled).toBe(true);

    fireEvent.change(screen.getByLabelText("Criterion 1 path"), { target: { value: "/x" } });
    expect(screen.getByText(/artifact needs a relative spec.path/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Create goal" }) as HTMLButtonElement).disabled).toBe(true);

    fireEvent.change(screen.getByLabelText("Criterion 1 path"), { target: { value: "ok.txt" } });
    expect((screen.getByRole("button", { name: "Create goal" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("calls onSubmit once with a clean draft, omits empty optional keys and resets after success", async () => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
    renderForm(onSubmit);
    fillBasics();
    addCriterion();
    setKind("artifact");
    fireEvent.change(screen.getByLabelText("Criterion 1 path"), { target: { value: "dist/a.bin" } });
    // SHA-256 and priority stay blank: both optional keys must be absent from the draft.
    fireEvent.change(screen.getByLabelText("Priority (optional)"), { target: { value: "" } });

    const submit = screen.getByRole("button", { name: "Create goal" });
    fireEvent.click(submit);
    fireEvent.click(submit);

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));
    expect(onSubmit).toHaveBeenCalledWith({
      title: "Ship the goal", outcome: "The outcome is real", level: "mission",
      criteria: [{ kind: "artifact", spec: { path: "dist/a.bin" } }],
    });
    await waitFor(() => expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe(""));
    expect(screen.queryByText(/a goal needs at least one criterion/)).toBeNull();   // pristine: no error list (native check)
    expect(screen.queryByLabelText("Criterion 1 kind")).toBeNull();
  });

  it("keeps input and shows the error when onSubmit throws", async () => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => { throw new Error("rejected by NEXUS"); });
    renderForm(onSubmit);
    fillBasics();
    addCriterion();
    setKind("owner_review");
    fireEvent.change(screen.getByLabelText("Criterion 1 question"), { target: { value: "Keep this" } });
    fireEvent.click(screen.getByRole("button", { name: "Create goal" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("rejected by NEXUS");
    expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe("Ship the goal");
    expect((screen.getByLabelText("Criterion 1 question") as HTMLInputElement).value).toBe("Keep this");
    expect((screen.getByRole("button", { name: "Create goal" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("disables Create goal while busy", () => {
    renderForm(vi.fn(async (_draft: GoalDraft) => {}), true);
    expect((screen.getByRole("button", { name: "Create goal" }) as HTMLButtonElement).disabled).toBe(true);
  });
});
