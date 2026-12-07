// Shell/router tests (mission R2, task R2-C). The bootstrap never runs under vitest (`import.meta.env.MODE`), so the
// exported matcher and `MobileApp` can be exercised with controlled history and a fake client/store.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type {
  ExecutionInfo, ExecutionRole, ProjectSummary, ProvidersInfo, RuntimeSettingsInfo, Snapshot, TaskDiff,
} from "../api/types";
import { MobileError } from "./client";
import type { MobileClientLike } from "./shared";
import type { Credential, CredentialStore } from "./storage";
import { MobileApp, matchRoute, takePairFragment } from "./main";

// G7/T7A: the exact owner-facing language rendered by `NeedsRepairNotice` (client.ts NEEDS_REPAIR_MESSAGE).
const NEEDS_REPAIR_TEXT = "This device is no longer accepted by the workstation — pair again";

const supervisor = { running: true, pid: 1, last_tick: "t", paused: false, stop_requested: false, runtime: "r" };

const project: ProjectSummary = {
  id: "alpha",
  name: "Alpha",
  repo: null,
  base_branch: "main",
  supervisor,
  event_store: true,
  head_seq: 0,
};

const snapshot: Snapshot = {
  api_version: 1,
  project_id: "alpha",
  generated_at_utc: "t",
  supervisor,
  tasks_source: "tasks.json (authoritative)",
  tasks: [],
  runs: [],
  head_seq: 0,
  drift: [],
  lease: null,
  auth_hold: null,
  configured: { worker_model: null, architect_model: null, max_workers: null, auto_architect: null, source: "config" },
};

const role = (): ExecutionRole => ({
  harness: null,
  harness_version_tested: null,
  model_configured: null,
  reasoning_effort: {
    options: [],
    model_default: null,
    warnings: {},
    current: null,
    scope: null,
    change_in_session: null,
    confirmation: "none",
  },
  last_applied: null,
});

const execution: ExecutionInfo = {
  project_id: "alpha",
  roles: { principal: role(), worker: role() },
  note: "",
};

const diff: TaskDiff = {
  task: "T1",
  base: "main",
  branch: "r2-task",
  files: [],
  commits: [],
  patch: "",
  truncated: false,
  trust: "untrusted",
};

const settings: RuntimeSettingsInfo = {
  settings: [{
    key: "max_auto_retries", group: "recovery", type: "int", min: 0, max: 10,
    label: "Automatic retries after a fast failure", value: 3, default: 3,
  }],
  groups: ["recovery"],
  applies: "next supervisor tick",
};

const providers: ProvidersInfo = {
  providers: [{
    provider: "groq", mode: "free_only", configured_mode: "free_only", mechanism: "free_tier",
    budgets: {}, models: [], problems: [],
  }],
  legacy: "providers without an entry keep their existing behaviour",
  modes: ["disabled", "free_only", "paid_uncapped", "paid_capped", "legacy"],
  mechanisms: ["free_tier", "prepaid", "pay_as_you_go", "subscription", "local"],
};

const credential: Credential = { deviceId: "dev1", hostId: "h-0123456789abcdef0123", key: {} as CryptoKey,
                                 projects: ["alpha"], status: "active" };

function storeWith(value: Credential | null): CredentialStore {
  return {
    persistent: true,
    load: vi.fn(async () => value),
    save: vi.fn(async () => undefined),
    clear: vi.fn(async () => undefined),
  };
}

function makeClient(options: { needsRepair?: boolean | (() => Promise<boolean>) } = {}) {
  const get = vi.fn(async (path: string): Promise<unknown> => {
    if (path === "/r/v1/projects") return { projects: [project] };
    if (path.startsWith("/r/v1/projects/alpha/snapshot")) return snapshot;
    if (path.includes("/events")) return { events: [] };
    if (path.includes("/conversation")) return { items: [], next_after: 0, messages: [] };
    if (path.includes("/execution")) return execution;
    if (path.includes("/tasks/T1/diff")) return diff;
    throw new Error(`unexpected path ${path}`);
  });
  const client: MobileClientLike = {
    pair: vi.fn(async () => ({ deviceId: "dev1", hostId: "h-0123456789abcdef0123", hostName: null,
                               confirmationCode: "123456", projects: [], status: "pending" })),
    get: get as unknown as MobileClientLike["get"],
    command: vi.fn(async () => ({ command_id: "c1", state: "accepted" })),
    checkConfirmed: vi.fn(async () => true),
  };
  // Only clients that can report the persisted flag get the method, so the absent-method path stays reachable.
  if (options.needsRepair !== undefined) {
    const value = options.needsRepair;
    client.needsRepair = vi.fn(async () => (typeof value === "function" ? value() : value));
  }
  return { client, get };
}

beforeEach(() => {
  window.history.replaceState(null, "", "/app/");
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("matchRoute", () => {
  it("matches every shell route", () => {
    expect(matchRoute("/app")).toEqual({ name: "projects" });
    expect(matchRoute("/app/")).toEqual({ name: "projects" });
    expect(matchRoute("/app/pair")).toEqual({ name: "pair" });
    expect(matchRoute("/app/p/alpha")).toEqual({ name: "home", projectId: "alpha" });
    expect(matchRoute("/app/p/alpha/chat")).toEqual({ name: "chat", projectId: "alpha" });
    expect(matchRoute("/app/p/alpha/controls")).toEqual({ name: "controls", projectId: "alpha" });
    expect(matchRoute("/app/p/alpha/operations")).toEqual({ name: "operations", projectId: "alpha" });
    expect(matchRoute("/app/p/alpha/policies")).toEqual({ name: "policies", projectId: "alpha" });
    expect(matchRoute("/app/p/alpha/diff/T-1_a.b")).toEqual({ name: "diff", projectId: "alpha", taskId: "T-1_a.b" });
    // The shortest allowed project id (first character + one more).
    expect(matchRoute("/app/p/ab")).toEqual({ name: "home", projectId: "ab" });
  });

  it("sends invalid ids and unknown paths to the projects route", () => {
    const unknown = [
      "/app/p/A", // uppercase is not a project id
      "/app/p/-alpha", // must start alphanumeric
      "/app/p/a", // too short
      `/app/p/${"a".repeat(41)}`, // too long
      "/app/p/alpha/thread", // unknown section
      "/app/p/alpha/diff/%2F", // not a task id
      `/app/p/alpha/diff/${"x".repeat(65)}`, // too long
      "/app/p/alpha/diff/T1/extra",
      "/app/x",
      "/app/p",
      "/elsewhere",
      "/",
    ];
    for (const path of unknown) expect(matchRoute(path)).toEqual({ name: "projects" });
  });

  it("matches the goals route and still falls back from an invalid id", () => {
    expect(matchRoute("/app/p/alpha/goals")).toEqual({ name: "goals", projectId: "alpha" });
    expect(matchRoute("/app/p/BAD/goals")).toEqual({ name: "projects" });
    expect(matchRoute("/app/p/alpha/goals/extra")).toEqual({ name: "projects" });
  });

  it("matches the usage route and still falls back from an invalid id (D26)", () => {
    expect(matchRoute("/app/p/alpha/usage")).toEqual({ name: "usage", projectId: "alpha" });
    expect(matchRoute("/app/p/BAD/usage")).toEqual({ name: "projects" });
    expect(matchRoute("/app/p/alpha/usage/extra")).toEqual({ name: "projects" });
  });
});

describe("takePairFragment", () => {
  it("removes the secret from history and returns it on the pair route", () => {
    window.history.replaceState(null, "", "/app/pair#s3cr3t-token");
    const replace = vi.fn((url: string) => window.history.replaceState(null, "", url));

    const secret = takePairFragment(window.location, replace);

    expect(secret).toBe("s3cr3t-token");
    expect(replace).toHaveBeenCalledWith("/app/pair");
    expect(window.location.pathname).toBe("/app/pair");
    expect(window.location.hash).toBe("");
    expect(window.location.href).not.toContain("s3cr3t");
  });

  it("leaves other routes and empty fragments alone", () => {
    window.history.replaceState(null, "", "/app/p/alpha#not-a-secret");
    const replace = vi.fn();
    expect(takePairFragment(window.location, replace)).toBeNull();
    expect(replace).not.toHaveBeenCalled();

    window.history.replaceState(null, "", "/app/pair");
    expect(takePairFragment(window.location, replace)).toBeNull();
    expect(replace).not.toHaveBeenCalled();
  });
});

describe("MobileApp", () => {
  it("sends an unauthenticated start to the pair screen", async () => {
    const { client } = makeClient();
    render(<MobileApp client={client} store={storeWith(null)} />);

    expect(await screen.findByText("Pair this device")).toBeTruthy();
    expect(window.location.pathname).toBe("/app/pair");
    expect(window.location.hash).toBe("");
  });

  it("prefills the pair screen from a fragment that history no longer contains", async () => {
    window.history.replaceState(null, "", "/app/pair#one-time-secret");
    const secret = takePairFragment(window.location, (url) =>
      window.history.replaceState(null, "", url),
    );
    const { client } = makeClient();
    render(<MobileApp client={client} store={storeWith(null)} initialSecret={secret} />);

    const input = (await screen.findByLabelText("Pairing secret")) as HTMLInputElement;
    expect(input.value).toBe("one-time-secret");
    expect(window.location.pathname).toBe("/app/pair");
    expect(window.location.hash).toBe("");
  });

  it("canonicalises an invalid deep link to /app/", async () => {
    window.history.replaceState(null, "", "/app/p/BAD");
    const { client } = makeClient();
    render(<MobileApp client={client} store={storeWith(credential)} />);

    expect(await screen.findByRole("button", { name: /Alpha/ })).toBeTruthy();
    expect(window.location.pathname).toBe("/app/");
  });

  it("navigates with pushState and popstate and renders the matching screen", async () => {
    const { client } = makeClient();
    render(<MobileApp client={client} store={storeWith(credential)} />);

    // /app/ → projects; a project tap pushes /app/p/alpha and renders home.
    fireEvent.click(await screen.findByRole("button", { name: /Alpha/ }));
    expect(window.location.pathname).toBe("/app/p/alpha");
    expect(await screen.findByText("Workers now")).toBeTruthy();

    // Bottom navigation pushes the chat route.
    fireEvent.click(screen.getByRole("button", { name: "Chat" }));
    expect(window.location.pathname).toBe("/app/p/alpha/chat");
    expect(await screen.findByText("You and the principal")).toBeTruthy();

    // Back/forward (popstate) re-reads the location and renders controls.
    window.history.pushState(null, "", "/app/p/alpha/controls");
    window.dispatchEvent(new PopStateEvent("popstate"));
    expect(await screen.findByText("Owner commands")).toBeTruthy();
    expect(window.location.pathname).toBe("/app/p/alpha/controls");

    // The read-only diff route is part of the same matcher.
    window.history.pushState(null, "", "/app/p/alpha/diff/T1");
    window.dispatchEvent(new PopStateEvent("popstate"));
    expect(await screen.findByText("Branch")).toBeTruthy();
    expect(window.location.pathname).toBe("/app/p/alpha/diff/T1");
  });

  it("renders the owner settings routes with the gateway reports", async () => {
    const get = vi.fn(async (path: string) => {
      if (path === "/r/v1/projects/alpha/settings") return settings;
      if (path === "/r/v1/providers") return providers;
      throw new Error(`unexpected path ${path}`);
    });
    const client: MobileClientLike = {
      pair: vi.fn(),
      get: get as unknown as MobileClientLike["get"],
      command: vi.fn(),
      checkConfirmed: vi.fn(),
    };

    window.history.replaceState(null, "", "/app/p/alpha/operations");
    render(<MobileApp client={client} store={storeWith(credential)} />);
    expect(await screen.findByText("Automatic retries after a fast failure")).toBeTruthy();
    expect(window.location.pathname).toBe("/app/p/alpha/operations");

    cleanup();
    window.history.replaceState(null, "", "/app/p/alpha/policies");
    render(<MobileApp client={client} store={storeWith(credential)} />);
    expect(await screen.findByRole("heading", { name: "Usage policy" })).toBeTruthy();
    expect(await screen.findByText("groq")).toBeTruthy();
    expect(window.location.pathname).toBe("/app/p/alpha/policies");
  });

  it("shows the persisted re-pair notice on a project route", async () => {
    window.history.replaceState(null, "", "/app/p/alpha");
    const { client } = makeClient({ needsRepair: true });
    render(<MobileApp client={client} store={storeWith(credential)} />);

    expect(await screen.findByText(NEEDS_REPAIR_TEXT)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Re-pair" })).toBeTruthy();
  });

  it("does not show the notice when the flag is clear (D26 legitimate path)", async () => {
    const { client } = makeClient({ needsRepair: false });
    render(<MobileApp client={client} store={storeWith(credential)} />);

    expect(await screen.findByRole("button", { name: /Alpha/ })).toBeTruthy();
    expect(client.needsRepair).toHaveBeenCalled();
    expect(screen.queryByText(NEEDS_REPAIR_TEXT)).toBeNull();
  });

  it("does not show the notice when the client has no needsRepair method", async () => {
    const { client } = makeClient();
    render(<MobileApp client={client} store={storeWith(credential)} />);

    expect(await screen.findByRole("button", { name: /Alpha/ })).toBeTruthy();
    expect(screen.queryByText(NEEDS_REPAIR_TEXT)).toBeNull();
  });

  it("navigates to the pair route from the notice's Re-pair button", async () => {
    window.history.replaceState(null, "", "/app/p/alpha");
    const { client } = makeClient({ needsRepair: true });
    render(<MobileApp client={client} store={storeWith(credential)} />);

    fireEvent.click(await screen.findByRole("button", { name: "Re-pair" }));

    expect(window.location.pathname).toBe("/app/pair");
    expect(await screen.findByText("Pair this device")).toBeTruthy();
    expect(screen.queryByText(NEEDS_REPAIR_TEXT)).toBeNull();
  });

  it("does not show the notice on the pair route", async () => {
    window.history.replaceState(null, "", "/app/pair");
    const { client } = makeClient({ needsRepair: true });
    render(<MobileApp client={client} store={storeWith(credential)} />);

    expect(await screen.findByText("Pair this device")).toBeTruthy();
    expect(screen.queryByText(NEEDS_REPAIR_TEXT)).toBeNull();
    expect(client.needsRepair).not.toHaveBeenCalled();
  });

  it("re-reads the flag on the next route so a cleared notice does not linger", async () => {
    window.history.replaceState(null, "", "/app/p/alpha");
    let flagged = true;
    const { client } = makeClient({ needsRepair: () => Promise.resolve(flagged) });
    render(<MobileApp client={client} store={storeWith(credential)} />);
    expect(await screen.findByText(NEEDS_REPAIR_TEXT)).toBeTruthy();
    expect(await screen.findByText("Workers now")).toBeTruthy();

    flagged = false; // what the client persists after a successful re-pairing clears the flag
    fireEvent.click(screen.getByRole("button", { name: "Chat" }));

    await waitFor(() => {
      expect(screen.queryByText(NEEDS_REPAIR_TEXT)).toBeNull();
      expect(client.needsRepair).toHaveBeenCalledTimes(2);
    });
  });

  it("returns to pairing when a signed request reports a revoked device", async () => {
    const { client, get } = makeClient();
    get.mockRejectedValue(new MobileError("unauthorized", "revoked", { status: 401, pending: false }));
    render(<MobileApp client={client} store={storeWith(credential)} />);

    expect(await screen.findByText("Pair this device")).toBeTruthy();
    expect(window.location.pathname).toBe("/app/pair");
  });
});
