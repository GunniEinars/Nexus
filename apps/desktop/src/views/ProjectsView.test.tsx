import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import { parseValidation, ProjectsView } from "./ProjectsView";

afterEach(cleanup);
const sup = { running: false, pid: null, last_tick: null, paused: false, stop_requested: false, runtime: null };
const proj = { id: "alpha", name: "Alpha", repo: "C:\\r\\alpha", base_branch: "main", supervisor: sup, event_store: true, head_seq: 3 };
const ok = JSON.stringify({ ok: true, repo: "C:\\r\\beta", base_branch: "main", suggested_id: "beta",
  checks: [{ name: "repository", ok: true, detail: "git repository" }, { name: "registry", ok: true, detail: "not registered yet" }] });
const bad = JSON.stringify({ ok: false, repo: null, base_branch: null, suggested_id: null,
  checks: [{ name: "repository", ok: false, detail: "not a git repository" }] });

const bridge = () => new FakeBridge({ projects: [proj], snapshots: {}, events: {} });
const btn = (name: string | RegExp) => screen.getByRole("button", { name }) as HTMLButtonElement;

describe("projects onboarding (D42)", () => {
  it("parses only well-formed validation reports", () => {
    expect(parseValidation(ok)?.suggested_id).toBe("beta");
    expect(parseValidation("not json")).toBeNull();
    expect(parseValidation("{}")).toBeNull();
  });

  it("validates before it lets the owner continue, then registers with the reviewed values", async () => {
    const b = bridge();
    b.projectResults.validate = bad;
    render(<ProjectsView projects={[proj]} selected="alpha" bridge={b} onOpen={() => undefined}
                         defaults={{ worker_model: "stub/model", architect_model: "stub-arch", max_workers: 3 }} />);
    fireEvent.click(btn(/Register a project/));
    fireEvent.change(screen.getByLabelText("Repository path"), { target: { value: "C:\\r\\beta" } });
    await act(async () => { fireEvent.click(btn(/Validate/)); });
    expect(screen.getByText("not a git repository")).toBeTruthy();
    expect(btn("Continue").disabled).toBe(true);
    b.projectResults.validate = ok;
    await act(async () => { fireEvent.click(btn(/Validate/)); });
    fireEvent.click(btn("Continue"));
    expect((screen.getByLabelText("Project id") as HTMLInputElement).value).toBe("beta");   // suggested from the repository
    fireEvent.change(screen.getByLabelText("Project id"), { target: { value: "Bad Id" } });
    expect(btn("Continue").disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Project id"), { target: { value: "beta" } });
    fireEvent.click(btn("Continue"));
    expect((screen.getByLabelText("Worker model") as HTMLInputElement).value).toBe("stub/model");
    fireEvent.click(btn("Continue"));
    expect(b.projectCalls.filter((c) => c.action === "init")).toEqual([]);                 // nothing registered yet
    await act(async () => { fireEvent.click(btn("Register project")); });
    expect(b.projectCalls.filter((c) => c.action === "init")).toEqual([{ action: "init", args: {
      repo: "C:\\r\\beta", id: "beta", name: "", worker_model: "stub/model", architect_model: "stub-arch", max_workers: "3" } }]);
    const validations = b.projectCalls.filter((c) => c.action === "validate");
    expect(validations[validations.length - 1]).toEqual({ action: "validate", args: { repo: "C:\\r\\beta", id: "beta" } });
    expect(await screen.findByText(/beta registered/)).toBeTruthy();
  });

  it("does not register when the final validation fails", async () => {
    const b = bridge();
    b.projectResults.validate = ok;
    render(<ProjectsView projects={[proj]} selected="alpha" bridge={b} onOpen={() => undefined}
                         defaults={{ worker_model: "stub/model", architect_model: "stub-arch", max_workers: 2 }} />);
    fireEvent.click(btn(/Register a project/));
    fireEvent.change(screen.getByLabelText("Repository path"), { target: { value: "C:\\r\\beta" } });
    await act(async () => { fireEvent.click(btn(/Validate/)); });
    fireEvent.click(btn("Continue")); fireEvent.click(btn("Continue")); fireEvent.click(btn("Continue"));
    b.projectResults.validate = bad;                                                          // e.g. registered meanwhile
    await act(async () => { fireEvent.click(btn("Register project")); });
    expect(b.projectCalls.filter((c) => c.action === "init")).toEqual([]);
    expect(screen.getByText("not a git repository")).toBeTruthy();                           // back on the checks
  });

  it("shows the full project and temp-folder path in title when the card truncates it (D8)", () => {
    const temp = "C:\\Users\\x\\AppData\\Local\\Temp\\claude\\c--Users-goe-dcc";
    const p = { ...proj, id: "tmp", name: "Temp project", repo: temp };
    render(<ProjectsView projects={[p]} selected="alpha" bridge={bridge()} onOpen={() => undefined} />);
    const value = screen.getByText(temp, { selector: ".mono" });
    expect(value.getAttribute("title")).toBe(temp);
    expect(value.closest(".proj-repo")?.getAttribute("title")).toBe(temp);
  });

  it("archives only after confirmation and only when the supervisor is stopped", async () => {
    const b = bridge();
    const running = { ...proj, id: "live", name: "Live", supervisor: { ...sup, running: true, pid: 1 } };
    render(<ProjectsView projects={[proj, running]} selected="alpha" bridge={b} onOpen={() => undefined} />);
    expect(screen.getAllByRole("button", { name: /Archive/ }).length).toBe(1);              // not offered while running
    fireEvent.click(btn(/Archive/));
    expect(b.projectCalls.filter((c) => c.action === "archive")).toEqual([]);
    await act(async () => { fireEvent.click(btn("Archive")); });
    expect(b.projectCalls.filter((c) => c.action === "archive")).toEqual([{ action: "archive", args: { id: "alpha" } }]);
    expect(await screen.findByText(/untouched/)).toBeTruthy();
  });
});
