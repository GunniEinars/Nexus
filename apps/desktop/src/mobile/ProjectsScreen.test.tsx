import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ProjectSummary } from "../api/types";
import { MobileError } from "./client";
import type { MobileClientLike } from "./shared";
import { ProjectsScreen } from "./ProjectsScreen";

const sup = (running: boolean, paused = false) =>
  ({ running, pid: running ? 42 : null, last_tick: "t", paused, stop_requested: false, runtime: "abc" });

const project = (id: string, name: string | null, running: boolean, paused = false): ProjectSummary => ({
  id, name, repo: null, base_branch: "main", supervisor: sup(running, paused), event_store: true, head_seq: 1,
});

function setup(getImpl: (path: string) => Promise<unknown>) {
  const get = vi.fn(getImpl);
  const command = vi.fn();
  const pair = vi.fn();
  const checkConfirmed = vi.fn();
  const client: MobileClientLike = { get: get as unknown as MobileClientLike["get"], command, pair, checkConfirmed };
  return { client, get };
}

afterEach(cleanup);

describe("ProjectsScreen", () => {
  it("lists projects with their supervisor state and opens one on tap", async () => {
    const { client } = setup(async () => ({
      projects: [project("p1", "Project One", true, true), project("p2", "Project Two", false)],
    }));
    const onOpen = vi.fn();
    render(<ProjectsScreen client={client} onOpen={onOpen} />);

    expect(await screen.findByText("Project One")).toBeTruthy();
    expect(screen.getByText("running · paused")).toBeTruthy();
    expect(screen.getByText("supervisor offline")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: /Project One/ }));
    expect(onOpen).toHaveBeenCalledWith("p1");
  });

  it("shows the empty state for a device with no projects", async () => {
    const { client } = setup(async () => ({ projects: [] }));
    render(<ProjectsScreen client={client} onOpen={vi.fn()} />);
    expect(await screen.findByText("No projects")).toBeTruthy();
  });

  it("shows the revoked re-pair state on a non-pending 401", async () => {
    const { client } = setup(async () => { throw new MobileError("unauthorized", "revoked", { status: 401, pending: false }); });
    const onPairAgain = vi.fn();
    render(<ProjectsScreen client={client} onOpen={vi.fn()} onPairAgain={onPairAgain} />);

    expect(await screen.findByText("This device is no longer paired")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Pair again" }));
    expect(onPairAgain).toHaveBeenCalledTimes(1);
  });

  it("waits for confirmation when the device is still pending", async () => {
    const { client } = setup(async () => { throw new MobileError("unauthorized", "pending", { status: 401, pending: true }); });
    render(<ProjectsScreen client={client} onOpen={vi.fn()} />);
    expect(await screen.findByText("Waiting for confirmation")).toBeTruthy();
  });

  it("says remote access is disabled on the workstation", async () => {
    const { client } = setup(async () => { throw new MobileError("disabled", "remote access is disabled"); });
    render(<ProjectsScreen client={client} onOpen={vi.fn()} />);
    expect(await screen.findByText("Remote access is disabled on the workstation")).toBeTruthy();
  });

  it("uses touch targets for project rows", async () => {
    const { client } = setup(async () => ({ projects: [project("p1", "Project One", true)] }));
    render(<ProjectsScreen client={client} onOpen={vi.fn()} />);
    const row = await screen.findByRole("button", { name: /Project One/ });
    expect(row.className).toContain("mt-touch");
  });

  it("renders the name and the slug as separate elements, with the slug muted", async () => {
    const name = "dcc-auto (integration clone) with a deliberately long project name";
    const { client } = setup(async () => ({ projects: [project("dcc-auto", name, true)] }));
    render(<ProjectsScreen client={client} onOpen={vi.fn()} />);

    const nameEl = await screen.findByText(name);
    const slugEl = screen.getByText("dcc-auto");

    // Separate elements on separate lines: neither contains the other and both share the text column.
    expect(nameEl).not.toBe(slugEl);
    expect(nameEl.contains(slugEl)).toBe(false);
    expect(slugEl.contains(nameEl)).toBe(false);
    expect(nameEl.parentElement).toBe(slugEl.parentElement);
    expect(nameEl.parentElement?.className).toContain("mt-project-text");

    // The full name survives the two-line clamp in `title`.
    expect(nameEl.getAttribute("title")).toBe(name);

    // The slug is its own muted line (block-level, muted token class and the project-id style).
    expect(slugEl.tagName).toBe("SPAN");
    expect(slugEl.className).toContain("mt-project-id");
    expect(slugEl.className).toContain("mt-muted");
  });
});
