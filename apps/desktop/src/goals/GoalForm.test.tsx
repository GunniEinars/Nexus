import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LIMIT_LABELS, MAX_LIMIT_INTEGER, MANDATE_ERROR, type GoalDraft } from "./model";
import type { Goal, TaskView } from "../api/types";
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

// R1B: optional parent selection, limited to strictly higher levels.
function makeGoal(id: string, level: Goal["level"], title = `Goal ${id}`): Goal {
  return {
    goal_id: id, parent_id: null, level, title, outcome: "o", state: "active", priority: 50,
    responsible: "owner", spec: {}, limits: {}, created_by: "owner",
    created_utc: "2026-12-05T10:00:00Z", updated_utc: "2026-12-05T10:00:00Z", completed_utc: null,
    blocked_reason: null, version: 1, criteria: [], depends_on: [],
  };
}

const PARENT_GOALS: Goal[] = [
  makeGoal("P-1", "project", "Project goal"),
  makeGoal("M-1", "mission", "Mission goal"),
  makeGoal("W-1", "worker", "Worker goal"),
];

function renderWithGoals(onSubmit: (draft: GoalDraft) => Promise<void> | void, level = "mission") {
  render(<GoalForm tasks={[T1, T2]} goals={PARENT_GOALS} onSubmit={onSubmit} />);
  fireEvent.change(screen.getByLabelText("Level"), { target: { value: level } });
}

function parentSelect(): HTMLSelectElement {
  return screen.getByLabelText("Parent goal") as HTMLSelectElement;
}

function parentOptionValues(): string[] {
  return within(parentSelect()).getAllByRole("option").map((option) => (option as HTMLOptionElement).value);
}

describe("GoalForm — parent selection (R1B)", () => {
  it("offers only goals whose level is strictly higher and re-filters when the level changes", () => {
    renderWithGoals(vi.fn(async (_draft: GoalDraft) => {}), "worker");
    expect(parentOptionValues()).toEqual(["", "P-1", "M-1"]);      // project + mission, never worker/task peers

    fireEvent.change(screen.getByLabelText("Level"), { target: { value: "task" } });
    expect(parentOptionValues()).toEqual(["", "P-1", "M-1", "W-1"]);
  });

  it("clears a parent that is no longer strictly higher after a level change, and project has no options", () => {
    renderWithGoals(vi.fn(async (_draft: GoalDraft) => {}), "task");
    fireEvent.change(parentSelect(), { target: { value: "W-1" } });
    expect(parentSelect().value).toBe("W-1");

    fireEvent.change(screen.getByLabelText("Level"), { target: { value: "worker" } });
    expect(parentSelect().value).toBe("");                         // worker is not higher than worker
    expect(parentOptionValues()).toEqual(["", "P-1", "M-1"]);

    fireEvent.change(screen.getByLabelText("Level"), { target: { value: "project" } });
    expect(parentOptionValues()).toEqual([""]);
    expect(parentSelect().disabled).toBe(true);                    // project is top level
  });

  it("carries the chosen parent in the draft and omits it when none is chosen", async () => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
    renderWithGoals(onSubmit, "mission");
    fillBasics();
    addCriterion();
    fireEvent.change(screen.getByLabelText("Criterion 1 task"), { target: { value: "T1" } });
    fireEvent.change(parentSelect(), { target: { value: "P-1" } });
    fireEvent.click(screen.getByRole("button", { name: "Create goal" }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({
      title: "Ship the goal", outcome: "The outcome is real", level: "mission",
      criteria: [{ kind: "task_merged", spec: { task: "T1" } }], parent: "P-1",
    }));

    // With no parent selected the draft must not carry the key at all (the caller sends no `parent`).
    await waitFor(() => expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe(""));
    fillBasics();
    addCriterion();
    fireEvent.change(screen.getByLabelText("Criterion 1 task"), { target: { value: "T1" } });
    fireEvent.click(screen.getByRole("button", { name: "Create goal" }));
    await waitFor(() => expect(onSubmit).toHaveBeenLastCalledWith({
      title: "Ship the goal", outcome: "The outcome is real", level: "mission",
      criteria: [{ kind: "task_merged", spec: { task: "T1" } }],
    }));
    expect(Object.prototype.hasOwnProperty.call(onSubmit.mock.calls[1][0], "parent")).toBe(false);
  });
});

// R3C: optional linked mandate (GL7 / D87), validated exactly like the backend.
function mandateInput(): HTMLInputElement {
  return screen.getByLabelText("Mandate") as HTMLInputElement;
}

function createButton(): HTMLButtonElement {
  return screen.getByRole("button", { name: "Create goal" }) as HTMLButtonElement;
}

function fillValidDraft() {
  fillBasics();
  addCriterion();
  fireEvent.change(screen.getByLabelText("Criterion 1 task"), { target: { value: "T1" } });
}

describe("GoalForm — mandate (R3C)", () => {
  it.each(["PERSIST", "R2-X"])("sends the valid mandate %s as `mandate`", async (value) => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
    renderForm(onSubmit);
    fillValidDraft();
    fireEvent.change(mandateInput(), { target: { value } });
    expect(screen.queryByText(MANDATE_ERROR)).toBeNull();

    fireEvent.click(createButton());
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({
      title: "Ship the goal", outcome: "The outcome is real", level: "mission",
      criteria: [{ kind: "task_merged", spec: { task: "T1" } }], mandate: value,
    }));
  });

  it("omits the mandate key entirely when the input is empty (not linked)", async () => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
    renderForm(onSubmit);
    fillValidDraft();
    expect(mandateInput().value).toBe("");
    fireEvent.click(createButton());

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));
    const draft = onSubmit.mock.calls[0][0];
    expect(Object.prototype.hasOwnProperty.call(draft, "mandate")).toBe(false);
    expect(draft).toEqual({
      title: "Ship the goal", outcome: "The outcome is real", level: "mission",
      criteria: [{ kind: "task_merged", spec: { task: "T1" } }],
    });
  });

  it.each(["persist", "1ABC", "A".repeat(33), "PERSIST X", " PERSIST", "PERSIST "])(
    "shows an inline error and blocks submit for %s",
    (value) => {
      const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
      renderForm(onSubmit);
      fillValidDraft();
      fireEvent.change(mandateInput(), { target: { value } });

      expect(createButton().disabled).toBe(true);
      expect(mandateInput().getAttribute("aria-invalid")).toBe("true");
      expect(screen.getByText(MANDATE_ERROR)).toBeTruthy();
      fireEvent.click(createButton());
      expect(onSubmit).not.toHaveBeenCalled();
    },
  );
});

// R4H: optional goal budgets. Every accepted limit key has one field; empty means "not set".
const LIMIT_INPUTS: { label: string; key: string }[] = [
  { label: LIMIT_LABELS.max_continuations, key: "max_continuations" },
  { label: LIMIT_LABELS.max_activations, key: "max_activations" },
  { label: LIMIT_LABELS.max_worker_runs, key: "max_worker_runs" },
  { label: LIMIT_LABELS.max_tokens, key: "max_tokens" },
  { label: LIMIT_LABELS.max_correction_cycles, key: "max_correction_cycles" },
];

function limitInput(label: string): HTMLInputElement {
  return screen.getByLabelText(label) as HTMLInputElement;
}

function setLimit(label: string, value: string) {
  fireEvent.change(limitInput(label), { target: { value } });
}

describe("GoalForm — budget and limits (R4H)", () => {
  it.each(LIMIT_INPUTS)("accepts a valid value for $label and sends only $key", async ({ label, key }) => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
    renderForm(onSubmit);
    fillValidDraft();
    setLimit(label, "7");
    expect(createButton().disabled).toBe(false);

    fireEvent.click(createButton());
    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));
    expect(onSubmit.mock.calls[0][0].limits).toEqual({ [key]: 7 });
  });

  it.each(LIMIT_INPUTS)("blocks $label for non-integer, zero, negative and too-large values", ({ label, key }) => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
    renderForm(onSubmit);
    fillValidDraft();
    const message = `${key} must be a positive integer at most 1,000,000`;
    for (const value of ["1.5", "0", "-2", String(MAX_LIMIT_INTEGER + 1)]) {
      setLimit(label, value);
      expect(createButton().disabled).toBe(true);
      expect(screen.getByText(message)).toBeTruthy();
    }
    fireEvent.click(createButton());
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("accepts max_wall_hours as a positive number and blocks zero, negative and too large", async () => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
    renderForm(onSubmit);
    fillValidDraft();
    const label = LIMIT_LABELS.max_wall_hours;
    const message = "max_wall_hours must be a positive number at most 8760";

    for (const value of ["0", "-1", "8760.5"]) {
      setLimit(label, value);
      expect(createButton().disabled).toBe(true);
      expect(screen.getByText(message)).toBeTruthy();
    }

    setLimit(label, "2.5");
    expect(createButton().disabled).toBe(false);
    fireEvent.click(createButton());
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({
      title: "Ship the goal", outcome: "The outcome is real", level: "mission",
      criteria: [{ kind: "task_merged", spec: { task: "T1" } }], limits: { max_wall_hours: 2.5 },
    }));
  });

  it("accepts a future ISO-8601 UTC deadline and blocks a bad, local or past one", async () => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
    renderForm(onSubmit);
    fillValidDraft();
    const label = LIMIT_LABELS.deadline_utc;
    const message = "deadline_utc must be an ISO-8601 UTC timestamp in the future";

    for (const value of ["2099-01-01T00:00:00", "2099-02-30T00:00:00Z", "2020-01-01T00:00:00Z", "soon"]) {
      setLimit(label, value);
      expect(createButton().disabled).toBe(true);
      expect(screen.getByText(message)).toBeTruthy();
    }

    setLimit(label, "2099-01-01T00:00:00Z");
    expect(createButton().disabled).toBe(false);
    fireEvent.click(createButton());
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({
      title: "Ship the goal", outcome: "The outcome is real", level: "mission",
      criteria: [{ kind: "task_merged", spec: { task: "T1" } }],
      limits: { deadline_utc: "2099-01-01T00:00:00Z" },
    }));
  });

  it("sends exactly the entered keys and parses every numeric field", async () => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
    renderForm(onSubmit);
    fillValidDraft();
    setLimit(LIMIT_LABELS.max_continuations, "4");
    setLimit(LIMIT_LABELS.max_activations, "10");
    setLimit(LIMIT_LABELS.max_worker_runs, "7");
    setLimit(LIMIT_LABELS.max_tokens, "1000");
    setLimit(LIMIT_LABELS.max_wall_hours, "2.5");
    setLimit(LIMIT_LABELS.max_correction_cycles, "3");
    setLimit(LIMIT_LABELS.deadline_utc, "2099-01-01T00:00:00Z");

    fireEvent.click(createButton());
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({
      title: "Ship the goal", outcome: "The outcome is real", level: "mission",
      criteria: [{ kind: "task_merged", spec: { task: "T1" } }],
      limits: {
        max_continuations: 4,
        max_activations: 10,
        max_worker_runs: 7,
        max_tokens: 1000,
        max_wall_hours: 2.5,
        deadline_utc: "2099-01-01T00:00:00Z",
        max_correction_cycles: 3,
      },
    }));
  });

  it("omits empty limits and the whole `limits` key when every limit field is empty", async () => {
    const onSubmit = vi.fn(async (_draft: GoalDraft) => {});
    renderForm(onSubmit);
    fillValidDraft();
    // One empty field alongside a filled one: only the filled key is sent.
    setLimit(LIMIT_LABELS.max_tokens, "10");
    setLimit(LIMIT_LABELS.max_activations, "");
    fireEvent.click(createButton());

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));
    expect(onSubmit.mock.calls[0][0].limits).toEqual({ max_tokens: 10 });

    // Reset after success: every limit field is empty and the next draft has no `limits` key at all.
    await waitFor(() => expect((screen.getByLabelText("Title") as HTMLInputElement).value).toBe(""));
    expect(limitInput(LIMIT_LABELS.max_tokens).value).toBe("");
    fillValidDraft();
    fireEvent.click(createButton());
    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(2));
    expect(Object.prototype.hasOwnProperty.call(onSubmit.mock.calls[1][0], "limits")).toBe(false);
  });
});
