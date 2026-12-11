import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import { DEFAULT_INTEGRATION_BRANCH, SetupWizard, TOOLCHAIN_UNAVAILABLE } from "./SetupWizard";

function finishButton(): HTMLButtonElement {
  return screen.getByRole("button", { name: "Finish" }) as HTMLButtonElement;
}

function confirmCreate(): void {
  const dialog = screen.getByRole("alertdialog", { name: "Confirm project creation" });
  fireEvent.click(within(dialog).getByRole("button", { name: "Create project" }));
}

afterEach(() => {
  cleanup();
});

describe("SetupWizard", () => {
  it("sets up an existing folder, shows the toolchain and sends one confirmed create_project", async () => {
    const bridge = new FakeBridge({
      projects: [], snapshots: {}, events: {},
      toolchainInfo: {
        tools: [
          { tool: "python", version: "3.13.1", available_at_low: true, note: null },
          { tool: "node", version: null, available_at_low: false, note: "only for another user" },
        ],
      },
    });
    const onDone = vi.fn();
    render(<SetupWizard bridge={bridge} onDone={onDone} />);

    expect(finishButton().disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Folder path"), { target: { value: "C:\\work\\demo-app" } });

    const tools = await screen.findByRole("list", { name: "Tools for workers" });
    expect(within(tools).getByText("python")).toBeTruthy();
    expect(within(tools).getByText(/3\.13\.1/)).toBeTruthy();
    expect(within(tools).getByText(/available to workers: yes/)).toBeTruthy();
    expect(within(tools).getByText(/available to workers: no/)).toBeTruthy();
    expect(within(tools).getByText(/only for another user/)).toBeTruthy();

    await waitFor(() => expect((screen.getByLabelText("Project id") as HTMLInputElement).value).toBe("demo-app"));
    fireEvent.change(screen.getByLabelText("Build command"), { target: { value: "npm run build" } });
    fireEvent.change(screen.getByLabelText("Test command"), { target: { value: "npm test" } });
    expect(finishButton().disabled).toBe(false);

    fireEvent.click(finishButton());
    expect(bridge.data.ownerActionCalls ?? []).toEqual([]);
    const dialog = screen.getByRole("alertdialog", { name: "Confirm project creation" });
    expect(dialog.textContent).toContain("Existing folder: C:\\work\\demo-app");

    confirmCreate();
    await waitFor(() => expect(bridge.data.ownerActionCalls).toHaveLength(1));
    const call = bridge.data.ownerActionCalls![0];
    expect(call.action).toBe("create_project");
    expect(call.args).toMatchObject({
      mode: "existing", id: "demo-app", path: "C:\\work\\demo-app",
      build_command: "npm run build", test_command: "npm test",
      integration_branch: DEFAULT_INTEGRATION_BRANCH, auto_principal: true,
    });
    expect("url" in call.args).toBe(false);
    expect("parent" in call.args).toBe(false);
    expect("github_private_repo" in call.args).toBe(false);

    await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
    expect(screen.getByRole("status").textContent).toContain("create_project ok");
  });

  it("shows a calm notice when the toolchain answer is missing", async () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {} });
    render(<SetupWizard bridge={bridge} onDone={() => {}} />);

    fireEvent.change(screen.getByLabelText("Folder path"), { target: { value: "C:\\work\\demo-app" } });
    expect(await screen.findByText(TOOLCHAIN_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByRole("list", { name: "Tools for workers" })).toBeNull();
  });

  it("keeps Finish disabled until the chosen source and the project id are valid", async () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {} });
    render(<SetupWizard bridge={bridge} onDone={() => {}} />);

    expect(finishButton().disabled).toBe(true);

    fireEvent.click(screen.getByLabelText("Start a brand-new project"));
    fireEvent.change(screen.getByLabelText("Parent folder"), { target: { value: "C:\\work" } });
    expect(finishButton().disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Project name"), { target: { value: "Demo" } });
    await waitFor(() => expect((screen.getByLabelText("Project id") as HTMLInputElement).value).toBe("demo"));
    expect(finishButton().disabled).toBe(false);

    fireEvent.change(screen.getByLabelText("Project id"), { target: { value: "Bad Id" } });
    expect(finishButton().disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Project id"), { target: { value: "demo" } });
    expect(finishButton().disabled).toBe(false);

    fireEvent.click(screen.getByLabelText("Clone from a URL"));
    expect(finishButton().disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Repository URL"), { target: { value: "https://example.com/acme/widget.git" } });
    expect(finishButton().disabled).toBe(false);
    fireEvent.change(screen.getByLabelText("Parent folder"), { target: { value: "" } });
    expect(finishButton().disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Parent folder"), { target: { value: "C:\\work" } });
    expect(finishButton().disabled).toBe(false);
  });

  it("offers the private GitHub repository only for a brand-new project", () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {} });
    render(<SetupWizard bridge={bridge} onDone={() => {}} />);

    expect(screen.queryByLabelText("Also create a private GitHub repository")).toBeNull();
    fireEvent.click(screen.getByLabelText("Clone from a URL"));
    expect(screen.queryByLabelText("Also create a private GitHub repository")).toBeNull();
    fireEvent.click(screen.getByLabelText("Start a brand-new project"));
    expect(screen.getByLabelText("Also create a private GitHub repository")).toBeTruthy();
  });

  it("clones from a URL into a parent folder after confirmation", async () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {} });
    render(<SetupWizard bridge={bridge} onDone={() => {}} />);

    fireEvent.click(screen.getByLabelText("Clone from a URL"));
    fireEvent.change(screen.getByLabelText("Repository URL"), {
      target: { value: "https://example.com/acme/widget.git" },
    });
    fireEvent.change(screen.getByLabelText("Parent folder"), { target: { value: "C:\\work" } });
    await waitFor(() => expect((screen.getByLabelText("Project id") as HTMLInputElement).value).toBe("widget"));

    fireEvent.click(finishButton());
    const dialog = screen.getByRole("alertdialog", { name: "Confirm project creation" });
    expect(dialog.textContent).toContain("Clone from https://example.com/acme/widget.git into C:\\work");
    confirmCreate();

    await waitFor(() => expect(bridge.data.ownerActionCalls).toHaveLength(1));
    const args = bridge.data.ownerActionCalls![0].args;
    expect(args).toMatchObject({
      mode: "clone", id: "widget", url: "https://example.com/acme/widget.git", parent: "C:\\work",
      integration_branch: DEFAULT_INTEGRATION_BRANCH, auto_principal: true,
    });
    expect("path" in args).toBe(false);
    expect("github_private_repo" in args).toBe(false);
  });

  it("starts a brand-new project, including the private GitHub choice", async () => {
    const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {} });
    const onDone = vi.fn();
    render(<SetupWizard bridge={bridge} onDone={onDone} />);

    fireEvent.click(screen.getByLabelText("Start a brand-new project"));
    fireEvent.change(screen.getByLabelText("Parent folder"), { target: { value: "C:\\work" } });
    fireEvent.change(screen.getByLabelText("Project name"), { target: { value: "My Widget" } });
    fireEvent.change(screen.getByLabelText("Template"), { target: { value: "rust" } });
    fireEvent.click(screen.getByLabelText("Also create a private GitHub repository"));
    await waitFor(() => expect((screen.getByLabelText("Project id") as HTMLInputElement).value).toBe("my-widget"));

    fireEvent.click(finishButton());
    const dialog = screen.getByRole("alertdialog", { name: "Confirm project creation" });
    expect(dialog.textContent).toContain("New project My Widget in C:\\work (Rust)");
    expect(dialog.textContent).toContain("A private GitHub repository will be created.");
    confirmCreate();

    await waitFor(() => expect(bridge.data.ownerActionCalls).toHaveLength(1));
    const args = bridge.data.ownerActionCalls![0].args;
    expect(args).toMatchObject({
      mode: "new", id: "my-widget", parent: "C:\\work", name: "My Widget", template: "rust",
      github_private_repo: true, integration_branch: DEFAULT_INTEGRATION_BRANCH, auto_principal: true,
    });
    expect("path" in args).toBe(false);
    expect("url" in args).toBe(false);
  });

  it("shows a failed answer and stays open for a retry", async () => {
    const bridge = new FakeBridge({
      projects: [], snapshots: {}, events: {},
      ownerActionResult: { ok: false, message: "That folder is not a git repository." },
    });
    const onDone = vi.fn();
    render(<SetupWizard bridge={bridge} onDone={onDone} />);

    fireEvent.change(screen.getByLabelText("Folder path"), { target: { value: "C:\\work\\demo-app" } });
    await waitFor(() => expect((screen.getByLabelText("Project id") as HTMLInputElement).value).toBe("demo-app"));
    fireEvent.click(finishButton());
    confirmCreate();

    expect(await screen.findByText("That folder is not a git repository.")).toBeTruthy();
    expect(onDone).not.toHaveBeenCalled();
    expect(screen.queryByRole("alertdialog", { name: "Confirm project creation" })).toBeNull();
    expect(bridge.data.ownerActionCalls).toHaveLength(1);
  });
});
