// RPB1: the "Report a problem" dialog. It opens from a ghost button, validates 1-4000 characters, submits the
// trimmed text as one `report_problem` command, thanks the owner and closes after 3 s, and keeps the text on failure.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ReportProblem, REPORT_PROBLEM_CLOSE_MS, REPORT_PROBLEM_SENT } from "./ReportProblem";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("ReportProblem", () => {
  it("opens from the ghost button and closes with Cancel", () => {
    render(<ReportProblem submit={vi.fn()} />);

    expect(screen.queryByRole("dialog", { name: "Report a problem" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Report a problem" }));

    const dialog = screen.getByRole("dialog", { name: "Report a problem" });
    expect(within(dialog).getByLabelText("What went wrong, and what did you expect?")).toBeTruthy();
    expect(within(dialog).getByRole("button", { name: "Send" })).toBeTruthy();

    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog", { name: "Report a problem" })).toBeNull();
  });

  it("keeps Send disabled for empty or whitespace text and text longer than 4000 characters", () => {
    render(<ReportProblem submit={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Report a problem" }));
    const textarea = screen.getByLabelText("What went wrong, and what did you expect?");
    const send = screen.getByRole("button", { name: "Send" }) as HTMLButtonElement;

    expect(send.disabled).toBe(true);

    fireEvent.change(textarea, { target: { value: "   " } });
    expect(send.disabled).toBe(true);

    fireEvent.change(textarea, { target: { value: "x".repeat(4001) } });
    expect(send.disabled).toBe(true);

    fireEvent.change(textarea, { target: { value: "x".repeat(4000) } });
    expect(send.disabled).toBe(false);
  });

  it("sends report_problem once with the trimmed text", async () => {
    let resolveSubmit: () => void = () => undefined;
    const submit = vi.fn(() => new Promise<void>((resolve) => { resolveSubmit = resolve; }));
    render(<ReportProblem submit={submit} />);
    fireEvent.click(screen.getByRole("button", { name: "Report a problem" }));
    const textarea = screen.getByLabelText("What went wrong, and what did you expect?");
    fireEvent.change(textarea, { target: { value: "  The Resume button took a while to appear.  " } });

    const send = screen.getByRole("button", { name: "Send" });
    fireEvent.click(send);
    fireEvent.click(send);

    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit).toHaveBeenCalledWith("report_problem", { text: "The Resume button took a while to appear." });

    await act(async () => { resolveSubmit(); });
  });

  it("thanks the owner on success and closes the dialog after 3 seconds", async () => {
    vi.useFakeTimers();
    const submit = vi.fn(async () => undefined);
    render(<ReportProblem submit={submit} />);
    fireEvent.click(screen.getByRole("button", { name: "Report a problem" }));
    fireEvent.change(screen.getByLabelText("What went wrong, and what did you expect?"),
      { target: { value: "Something went wrong." } });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Send" }));
      await Promise.resolve();
    });

    expect(screen.getByText(REPORT_PROBLEM_SENT)).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "Report a problem" })).toBeTruthy();

    await act(async () => { await vi.advanceTimersByTimeAsync(REPORT_PROBLEM_CLOSE_MS); });
    expect(screen.queryByRole("dialog", { name: "Report a problem" })).toBeNull();
  });

  it("shows the error in one line and keeps the text on failure", async () => {
    const submit = vi.fn(async () => { throw new Error("Server unavailable\nmore detail"); });
    render(<ReportProblem submit={submit} />);
    fireEvent.click(screen.getByRole("button", { name: "Report a problem" }));
    const textarea = screen.getByLabelText("What went wrong, and what did you expect?") as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: "The screen stayed blank." } });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Send" }));
      await Promise.resolve();
    });

    const alert = screen.getByRole("alert");
    expect(alert.textContent).toBe("Server unavailable");
    expect(textarea.value).toBe("The screen stayed blank.");
    expect(screen.queryByText(REPORT_PROBLEM_SENT)).toBeNull();
  });
});
