import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { FakeBridge } from "../api/bridge";
import type {
  CommandRecord,
  ExecutionInfo,
  ExecutionRole,
  HostInfo,
  HostProfile,
  HostTool,
  ProjectSummary,
  Snapshot,
} from "../api/types";
import { validateModelId } from "../connections/model";
import { TeamBuilder } from "./TeamBuilder";

const LOCAL_HINT = "Dispatch waits until the local runtime serves this model; there is no cloud fallback.";
const HOSTILE = "<img src=x onerror=alert(1)>";

type FakeData = ConstructorParameters<typeof FakeBridge>[0];

const PROJECT: ProjectSummary = {
  id: "p1",
  name: "Project One",
  repo: null,
  base_branch: "main",
  supervisor: { running: true, pid: 42, last_tick: "2026-12-05T12:00:00Z", paused: false, stop_requested: false, runtime: "abc" },
  event_store: true,
  head_seq: null,
};

const SNAPSHOT: Snapshot = {
  api_version: 1,
  project_id: "p1",
  generated_at_utc: "2026-12-05T12:00:00Z",
  supervisor: PROJECT.supervisor,
  tasks: [],
  tasks_source: "sqlite (authoritative)",
  runs: [],
  head_seq: null,
  drift: [],
  lease: null,
  auth_hold: null,
  configured: {
    worker_model: "deepseek/deepseek-flash",
    architect_model: "opus",
    max_workers: 3,
    auto_architect: false,
    source: "configuration, not an observation",
  },
};

function roleInfo(over: Partial<ExecutionRole> = {}): ExecutionRole {
  return {
    harness: "claude-code",
    harness_version_tested: "2.1.0",
    model_configured: "opus",
    reasoning_effort: {
      options: ["low", "medium", "high"],
      model_default: "medium",
      warnings: {},
      current: null,
      scope: null,
      change_in_session: null,
      confirmation: "none",
    },
    last_applied: null,
    ...over,
  };
}

function executionInfo(
  principal: Partial<ExecutionRole> = {},
  worker: Partial<ExecutionRole> = {},
): ExecutionInfo {
  return {
    project_id: "p1",
    roles: {
      principal: roleInfo({ harness: "claude-code", model_configured: "opus", ...principal }),
      worker: roleInfo({ harness: "kilo", model_configured: "deepseek/deepseek-flash", ...worker }),
    },
    note: "options come from the harness capability manifest",
  };
}

function makeBridge(over: Partial<FakeData> = {}): FakeBridge {
  return new FakeBridge({
    projects: [PROJECT],
    snapshots: { p1: SNAPSHOT },
    events: { p1: [] },
    execution: { p1: executionInfo() },
    commands: [],
    ...over,
  });
}

function harnessTool(over: Partial<HostTool> = {}): HostTool {
  return { role: "harness", found: [], selected: null, ...over };
}

/** R3D: a discovered host with both integrated harnesses, a found-without-adapter harness and absent ones. */
function hostWithHarnesses(over: Partial<HostProfile> = {}): HostInfo {
  return {
    identity: null,
    stale_hint: "",
    profile: {
      host_id: "h-1",
      name: null,
      discovered_utc: "2026-12-05T12:00:00Z",
      python: "",
      data_root: "",
      hardware: { os: "", machine: "", logical_cpus: 1 },
      tools: {
        claude: harnessTool({
          found: [{ path: "C:/tools/claude.exe", auto_select: true, version: "2.1.0" }],
          selected: "C:/tools/claude.exe",
          harness: "claude-code",
          adapter_manifest: true,
        }),
        kilo: harnessTool({
          found: [{ path: "C:/tools/kilo.exe", auto_select: true, version: "7.8.40" }],
          selected: "C:/tools/kilo.exe",
          harness: "kilo",
          adapter_manifest: true,
        }),
        codex: harnessTool({ harness: "codex", adapter_manifest: false }),
        gemini: harnessTool({
          found: [{ path: "C:/tools/gemini.exe", auto_select: true }],
          selected: "C:/tools/gemini.exe",
          harness: "gemini",
          adapter_manifest: false,
        }),
        opencode: harnessTool({ harness: "opencode", adapter_manifest: false }),
      },
      notes: [],
      ...over,
    },
  };
}

function record(over: Partial<CommandRecord> & Pick<CommandRecord, "kind" | "args">): CommandRecord {
  const now = new Date().toISOString();
  return {
    command_id: `c-${Math.random().toString(36).slice(2)}`,
    issued_by: "owner",
    issued_at_utc: now,
    state: "succeeded",
    result: null,
    updated_at_utc: now,
    ...over,
  };
}

function renderTeam(bridge: FakeBridge, submit = vi.fn(async () => undefined)) {
  const view = render(<TeamBuilder bridge={bridge} projectId="p1" submit={submit} />);
  return { bridge, submit, ...view };
}

// R8F: measured Antigravity and Codex entries. `status` and `qualified` are not declared on HostTool yet, so the
// fixtures are built as plain records and cast at the boundary; the component narrows them through harnessStatus.
const AG_MODEL = "gemini-4-hydrogen-high";
const AG_SIGNED_IN = {
  state: "signed_in",
  auth_route: "personal_google_oauth",
  quota: [],
  models: [{ id: AG_MODEL, label: "Gemini 4 Hydrogen (High)" }],
  billing: {},
};

function antigravityTool(over: Record<string, unknown> = {}): HostTool {
  return {
    role: "harness",
    found: [{ path: "C:/tools/agy.exe", auto_select: true, version: "1.5.25" }],
    selected: "C:/tools/agy.exe",
    harness: "antigravity",
    adapter_manifest: true,
    ...over,
  } as unknown as HostTool;
}

function codexTool(over: Record<string, unknown> = {}): HostTool {
  return {
    role: "harness",
    found: [{ path: "C:/tools/codex.exe", auto_select: true, version: "0.174.0" }],
    selected: "C:/tools/codex.exe",
    harness: "codex",
    adapter_manifest: true,
    ...over,
  } as unknown as HostTool;
}

/** R8F: a discovered host carrying measured Antigravity and Codex entries next to the R3D harness picture. */
function hostWithMeasuredHarnesses(over: {
  antigravity?: Record<string, unknown>;
  codex?: Record<string, unknown>;
} = {}): HostInfo {
  const base = hostWithHarnesses();
  const profile = base.profile!;
  return {
    ...base,
    profile: {
      ...profile,
      tools: {
        ...profile.tools,
        antigravity: antigravityTool(over.antigravity ?? { status: AG_SIGNED_IN }),
        codex: codexTool(over.codex ?? {}),
      },
    },
  } as unknown as HostInfo;
}

async function loaded() {
  await screen.findByLabelText("Principal model");
}

afterEach(cleanup);

describe("TeamBuilder model fields", () => {
  it("blocks an invalid principal and an unauthorized worker model, and enables a valid change (D26)", async () => {
    renderTeam(makeBridge());
    await loaded();

    const principal = screen.getByLabelText("Principal model");
    const principalApply = screen.getByRole("button", { name: "Apply principal model" }) as HTMLButtonElement;
    fireEvent.change(principal, { target: { value: "gpt-4o" } });
    expect(screen.getByText(validateModelId("principal", "gpt-4o")!)).toBeTruthy();
    expect(principalApply.disabled).toBe(true);
    fireEvent.change(principal, { target: { value: "sonnet" } });
    expect(principalApply.disabled).toBe(false);

    const worker = screen.getByLabelText("Worker model");
    const workerApply = screen.getByRole("button", { name: "Apply worker model" }) as HTMLButtonElement;
    fireEvent.change(worker, { target: { value: "openrouter/x" } });
    expect(screen.getByText(validateModelId("worker", "openrouter/x")!)).toBeTruthy();
    expect(workerApply.disabled).toBe(true);
    fireEvent.change(worker, { target: { value: "deepseek/deepseek-chat" } });
    expect(workerApply.disabled).toBe(false);
  });

  it("submits set_model exactly once for a double click, with the exact args", async () => {
    const { submit } = renderTeam(makeBridge());
    await loaded();

    fireEvent.change(screen.getByLabelText("Principal model"), { target: { value: "sonnet" } });
    const apply = screen.getByRole("button", { name: "Apply principal model" });
    fireEvent.click(apply);
    fireEvent.click(apply);

    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit).toHaveBeenCalledWith("set_model", { role: "principal", model: "sonnet" });
    expect(await screen.findByText("Accepted by NEXUS — applies from the next activation")).toBeTruthy();
  });

  it("shows the local-worker no-cloud-fallback hint for a local model", async () => {
    renderTeam(makeBridge());
    await loaded();

    expect(screen.queryByText(LOCAL_HINT)).toBeNull();
    fireEvent.change(screen.getByLabelText("Worker model"), { target: { value: "ollama/qwen3:8b" } });
    expect(screen.getByText(LOCAL_HINT)).toBeTruthy();
  });
});

describe("TeamBuilder capacity", () => {
  const HINT = "Fill a valid value to send capacity.";

  it("shows the capacity hint only for invalid values and keeps Apply enabled for valid ones (D13, D26)", async () => {
    const { submit } = renderTeam(makeBridge());
    await loaded();

    const max = screen.getByLabelText("Max workers") as HTMLInputElement;
    const local = screen.getByLabelText("Local max workers") as HTMLInputElement;
    const apply = screen.getByRole("button", { name: "Apply capacity" }) as HTMLButtonElement;
    const hint = () => screen.queryByText(HINT);

    // The prefilled values are valid: no "fill a valid value" hint, and the legitimate path is enabled.
    expect(max.value).toBe("3");
    expect(hint()).toBeNull();
    expect(apply.disabled).toBe(false);

    // Sending only the edited field still works.
    fireEvent.change(local, { target: { value: "2" } });
    expect(hint()).toBeNull();
    expect(apply.disabled).toBe(false);
    await act(async () => { fireEvent.click(apply); });
    expect(submit).toHaveBeenCalledWith("set_capacity", { local_max_workers: 2 });
    expect(await screen.findByText("Accepted by NEXUS — applies to newly dispatched tasks")).toBeTruthy();

    // An out-of-range value is a real error: the hint appears and Apply is blocked.
    fireEvent.change(max, { target: { value: "17" } });
    expect(screen.getByText("Max workers must be an integer from 1 to 16.")).toBeTruthy();
    expect(hint()).toBeTruthy();
    expect(apply.disabled).toBe(true);

    // The required max value must not be empty.
    fireEvent.change(max, { target: { value: "" } });
    expect(hint()).toBeTruthy();
    expect(apply.disabled).toBe(true);

    fireEvent.change(max, { target: { value: "5" } });
    expect(hint()).toBeNull();
    expect(apply.disabled).toBe(false);
  });

  it("sends the current capacity when Apply is used without an edit, never an empty command", async () => {
    const { submit } = renderTeam(makeBridge());
    await loaded();

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Apply capacity" }));
    });
    expect(submit).toHaveBeenCalledWith("set_capacity", { max_workers: 3 });
  });
});

describe("TeamBuilder reasoning effort", () => {
  it("submits Model default without a value and a declared option with its value", async () => {
    const { submit } = renderTeam(makeBridge());
    await loaded();

    const select = screen.getByLabelText("Principal reasoning effort");
    expect((select as HTMLSelectElement).value).toBe("");
    fireEvent.click(screen.getByRole("button", { name: "Set principal effort" }));
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(1));
    expect(submit).toHaveBeenNthCalledWith(1, "set_execution", { role: "principal", control: "reasoning_effort" });

    fireEvent.change(select, { target: { value: "high" } });
    fireEvent.click(screen.getByRole("button", { name: "Set principal effort" }));
    await waitFor(() => expect(submit).toHaveBeenCalledTimes(2));
    expect(submit).toHaveBeenNthCalledWith(2, "set_execution", { role: "principal", control: "reasoning_effort", value: "high" });
  });

  it("pre-selects only the current override and never changes it on its own", async () => {
    const bridge = makeBridge({
      execution: {
        p1: executionInfo({
          reasoning_effort: {
            options: ["low", "high"],
            model_default: "medium",
            warnings: {},
            current: { value: "high", level: "project", origin: "owner" },
            scope: null,
            change_in_session: null,
            confirmation: "none",
          },
        }),
      },
    });
    renderTeam(bridge);
    await loaded();

    expect((screen.getByLabelText("Principal reasoning effort") as HTMLSelectElement).value).toBe("high");
    expect((screen.getByLabelText("Worker reasoning effort") as HTMLSelectElement).value).toBe("");
  });
});

describe("TeamBuilder command outcomes", () => {
  it("shows a rejected command's server error verbatim", async () => {
    const serverError = "provider 'openrouter' is not an authorized worker route (allowed: deepseek, ollama, lmstudio)";
    const bridge = makeBridge({
      commands: [record({
        kind: "set_model",
        args: { role: "worker", model: "deepseek/deepseek-chat" },
        state: "rejected",
        result: { error: serverError },
      })],
    });
    renderTeam(bridge);
    await loaded();

    fireEvent.change(screen.getByLabelText("Worker model"), { target: { value: "deepseek/deepseek-chat" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply worker model" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(serverError);
  });

  it("shows Applied for a succeeded record and re-reads execution", async () => {
    const bridge = makeBridge({
      commands: [record({
        kind: "set_model",
        args: { role: "principal", model: "sonnet" },
        state: "succeeded",
        result: { role: "principal", model: "sonnet" },
      })],
    });
    let executions = 0;
    const original = bridge.execution.bind(bridge);
    bridge.execution = async (projectId: string) => {
      executions += 1;
      return original(projectId);
    };
    renderTeam(bridge);
    await loaded();
    expect(executions).toBe(1);

    fireEvent.change(screen.getByLabelText("Principal model"), { target: { value: "sonnet" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply principal model" }));

    expect(await screen.findByText("Applied")).toBeTruthy();
    await waitFor(() => expect(executions).toBeGreaterThanOrEqual(2));
  });

  it("renders untrusted model ids and server errors as text, never HTML", async () => {
    const bridge = makeBridge({
      execution: { p1: executionInfo({ model_configured: HOSTILE }) },
      commands: [record({
        kind: "set_model",
        args: { role: "principal", model: "sonnet" },
        state: "failed",
        result: { error: HOSTILE },
      })],
    });
    const { container } = renderTeam(bridge);
    await loaded();

    fireEvent.change(screen.getByLabelText("Principal model"), { target: { value: "sonnet" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply principal model" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain(HOSTILE);
    expect(screen.getAllByText(HOSTILE).length).toBeGreaterThan(0);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("[onerror]")).toBeNull();
  });
});

describe("TeamBuilder restore defaults", () => {
  it("sends nothing until confirmed, then exactly the two set_execution commands", async () => {
    const { submit } = renderTeam(makeBridge());
    await loaded();

    fireEvent.click(screen.getByRole("button", { name: "Restore defaults" }));
    expect(screen.getByRole("alertdialog", { name: "Confirm restore defaults" })).toBeTruthy();
    expect(submit).not.toHaveBeenCalled();

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Confirm restore" }));
    });

    await waitFor(() => expect(submit).toHaveBeenCalledTimes(2));
    expect(submit).toHaveBeenNthCalledWith(1, "set_execution", { role: "principal", control: "reasoning_effort", value: "medium" });
    expect(submit).toHaveBeenNthCalledWith(2, "set_execution", { role: "worker", control: "reasoning_effort", value: "high" });
  });
});

describe("App integration", () => {
  it("lists Connections and Team Builder in the Workspace group and opens Team Builder", async () => {
    render(<App bridge={makeBridge()} />);
    await screen.findByText("Needs attention");

    const workspace = screen.getByText("Workspace").parentElement!;
    expect(within(workspace).getByRole("button", { name: "Connections" })).toBeTruthy();
    const teamBuilder = within(workspace).getByRole("button", { name: "Team Builder" });
    expect(teamBuilder).toBeTruthy();

    fireEvent.click(teamBuilder);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Team Builder");
    expect(await screen.findByLabelText("Principal model")).toBeTruthy();
  });
});

describe("TeamBuilder discovered local models (D64)", () => {
  it("suggests discovered models and states this host's qualification for the typed one", async () => {
    const host = { identity: null, stale_hint: "", profile: { host_id: "h-1", name: null, discovered_utc: "", python: "", data_root: "",
      hardware: { os: "", machine: "", logical_cpus: 1 }, tools: {}, notes: [],
      local_models: [{
  runtime: "lmstudio", model: "pub/coder", worker_model: "lmstudio/pub/coder", display: "Coder", params: "26B",
  architecture: "x", quantization: "Q4_K_M", size_bytes: 18e9, vision: true, tool_use: true, max_context: 131072,
  loaded: false, memory_estimate_gb: 20.7, fits_now: false, facts_source: "lms ls --json",
  qualification: { status: "untested" },
}, {
  runtime: "ollama", model: "qwen3:4b", worker_model: "ollama/qwen3:4b", display: "qwen3:4b", params: "4.0B",
  architecture: "qwen3", quantization: "Q4_K_M", size_bytes: 2.5e9, vision: false, tool_use: true, max_context: null,
  loaded: false, memory_estimate_gb: 5, fits_now: true, facts_source: "manifest",
  qualification: { status: "not_qualified", evidence: "EVIDENCE 2026-12-05" },
}] } } as never;
    const { container } = renderTeam(makeBridge({ host }));
    await loaded();
    await waitFor(() => expect(container.querySelectorAll("#tb-local-models option").length).toBe(2));
    fireEvent.change(screen.getByLabelText("Worker model"), { target: { value: "ollama/qwen3:4b" } });
    expect(await screen.findByText(/Not qualified on this computer \(EVIDENCE 2026-12-05\)/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Worker model"), { target: { value: "lmstudio/pub/coder" } });
    expect(await screen.findByText(/Not yet qualified on this computer.*does not fit in the RAM free now/)).toBeTruthy();
  });
});

// R3D: harness availability. Kilo and Claude Code are informational choices; no harness-change command exists,
// so nothing in this section may call submit().
describe("TeamBuilder harness availability (R3D)", () => {
  it("offers Kilo and Claude Code, marks each role's current harness and disables the rest with reasons", async () => {
    renderTeam(makeBridge({ host: hostWithHarnesses() }));
    await loaded();

    const card = await screen.findByRole("region", { name: "Harness availability" });
    await within(card).findAllByText("Research only (D71)");

    const claudePrincipal = within(card).getByRole("radio", { name: "Claude Code for principal" }) as HTMLInputElement;
    expect(claudePrincipal.disabled).toBe(false);
    expect(claudePrincipal.checked).toBe(true);
    const kiloPrincipal = within(card).getByRole("radio", { name: "Kilo for principal" }) as HTMLInputElement;
    expect(kiloPrincipal.disabled).toBe(false);
    expect(kiloPrincipal.checked).toBe(false);

    const kiloWorker = within(card).getByRole("radio", { name: "Kilo for worker" }) as HTMLInputElement;
    expect(kiloWorker.disabled).toBe(false);
    expect(kiloWorker.checked).toBe(true);
    const claudeWorker = within(card).getByRole("radio", { name: "Claude Code for worker" }) as HTMLInputElement;
    expect(claudeWorker.checked).toBe(false);

    for (const name of [
      "Codex for principal",
      "Antigravity for principal",
      "Pi for principal",
      "Gemini for principal",
      "OpenCode for principal",
    ]) {
      expect((within(card).getByRole("radio", { name }) as HTMLInputElement).disabled).toBe(true);
    }

    // Current is marked for each role; the reasons are the same phrases Connections shows.
    expect(within(card).getAllByText("current")).toHaveLength(2);
    expect(within(card).getAllByText("Not installed — owner action required").length).toBeGreaterThan(0);
    expect(within(card).getAllByText("Research only (D71)").length).toBeGreaterThan(0);
    expect(within(card).getAllByText("Found — no adapter").length).toBeGreaterThan(0);
    expect(within(card).getAllByText("Not found — no adapter").length).toBeGreaterThan(0);
    expect(within(card).getAllByText("Integrated").length).toBeGreaterThan(0);
  });

  it("submits no command when the harness section is interacted with", async () => {
    const { submit, bridge } = renderTeam(makeBridge({ host: hostWithHarnesses() }));
    await loaded();

    const card = await screen.findByRole("region", { name: "Harness availability" });
    await within(card).findAllByText("Research only (D71)");

    fireEvent.click(within(card).getByRole("radio", { name: "Kilo for principal" }));
    fireEvent.click(within(card).getByRole("radio", { name: "Codex for principal" }));
    fireEvent.click(within(card).getByRole("radio", { name: "Pi for worker" }));

    expect(submit).not.toHaveBeenCalled();
    expect(bridge.submitted).toHaveLength(0);
    // The read-only group still reflects the configured harness, not the click.
    expect((within(card).getByRole("radio", { name: "Claude Code for principal" }) as HTMLInputElement).checked)
      .toBe(true);
    expect((within(card).getByRole("radio", { name: "Kilo for principal" }) as HTMLInputElement).checked)
      .toBe(false);
  });

  it("shows unknown availability before discovery has run", async () => {
    renderTeam(makeBridge());
    await loaded();

    const card = await screen.findByRole("region", { name: "Harness availability" });
    expect(within(card).getAllByText("unknown").length).toBeGreaterThan(0);
    expect((within(card).getByRole("radio", { name: "Claude Code for principal" }) as HTMLInputElement).disabled)
      .toBe(false);
  });
});

// R8F: only compatible and authorized harness/model combinations are offered. The radios stay informational;
// no harness-change command exists and no submit from this section may carry a `harness` field.
describe("TeamBuilder harness/model gating (R8F)", () => {
  async function harnessCard() {
    return screen.findByRole("region", { name: "Harness availability" });
  }

  function radio(card: HTMLElement, name: string): HTMLInputElement {
    return within(card).getByRole("radio", { name }) as HTMLInputElement;
  }

  it("offers Antigravity only when signed in on the personal Google OAuth route with a listed model", async () => {
    renderTeam(makeBridge({ host: hostWithMeasuredHarnesses() }));
    await loaded();

    const card = await harnessCard();
    expect(radio(card, "Antigravity for principal").disabled).toBe(false);
    expect(within(card).getAllByText(AG_MODEL).length).toBeGreaterThan(0);
  });

  const failing = [
    { name: "not signed in", entry: { status: { ...AG_SIGNED_IN, state: "not_signed_in" } }, reason: "not signed in" },
    { name: "on a refused auth route", entry: { status: { ...AG_SIGNED_IN, auth_route: "api_key" } }, reason: "route refused" },
    { name: "with no listed model", entry: { status: { ...AG_SIGNED_IN, models: [] } }, reason: "model not listed" },
    { name: "not installed", entry: { found: [], selected: null, status: AG_SIGNED_IN }, reason: "not found" },
  ];
  for (const item of failing) {
    it(`disables Antigravity with the reason "${item.reason}" when ${item.name}`, async () => {
      renderTeam(makeBridge({ host: hostWithMeasuredHarnesses({ antigravity: item.entry }) }));
      await loaded();

      const card = await harnessCard();
      expect(radio(card, "Antigravity for principal").disabled).toBe(true);
      expect(within(card).getAllByText(item.reason).length).toBeGreaterThan(0);
    });
  }

  it("disables Codex with \"adapter not yet qualified\" until the profile reports qualified", async () => {
    const first = renderTeam(makeBridge({
      host: hostWithMeasuredHarnesses({ codex: { found: [], selected: null } }),
    }));
    await loaded();

    let card = await harnessCard();
    expect(radio(card, "Codex for principal").disabled).toBe(true);
    expect(within(card).getAllByText("adapter not yet qualified").length).toBeGreaterThan(0);
    first.unmount();

    renderTeam(makeBridge({
      host: hostWithMeasuredHarnesses({
        codex: { qualified: true, status: { state: "signed_in", auth_route: "chatgpt", models: [{ id: "gpt-5-codex" }] } },
      }),
    }));
    await loaded();

    card = await harnessCard();
    expect(radio(card, "Codex for principal").disabled).toBe(false);
    expect(within(card).queryByText("adapter not yet qualified")).toBeNull();
  });

  it("offers Kilo only with the project's authorized DeepSeek route", async () => {
    renderTeam(makeBridge({
      host: hostWithHarnesses(),
      snapshots: {
        p1: { ...SNAPSHOT, configured: { ...SNAPSHOT.configured, worker_model: "openrouter/x" } },
      },
    }));
    await loaded();

    const card = await harnessCard();
    expect(radio(card, "Kilo for principal").disabled).toBe(true);
    expect(within(card).getAllByText("route refused").length).toBeGreaterThan(0);
    expect(radio(card, "Claude Code for principal").disabled).toBe(false);
  });

  it("refuses a model Antigravity does not list for an Antigravity role", async () => {
    const bridge = makeBridge({
      host: hostWithMeasuredHarnesses(),
      execution: { p1: executionInfo({ harness: "antigravity", model_configured: "gemini-old" }) },
    });
    const submit = vi.fn(async (_kind: string, _args?: Record<string, unknown>) => undefined);
    render(<TeamBuilder bridge={bridge} projectId="p1" submit={submit} />);
    await loaded();

    const input = screen.getByLabelText("Principal model");
    const apply = screen.getByRole("button", { name: "Apply principal model" }) as HTMLButtonElement;

    fireEvent.change(input, { target: { value: "gemini-unlisted" } });
    expect(screen.getByText("model not listed for Antigravity on this computer")).toBeTruthy();
    expect(apply.disabled).toBe(true);

    fireEvent.change(input, { target: { value: AG_MODEL } });
    expect(apply.disabled).toBe(false);
    await act(async () => { fireEvent.click(apply); });

    expect(submit).toHaveBeenCalledWith("set_model", { role: "principal", model: AG_MODEL });
    const args = submit.mock.calls[0][1] as Record<string, unknown>;
    expect("harness" in args).toBe(false);
  });

  it("keeps Claude Code and Kilo/DeepSeek as the defaults and never pre-selects Antigravity", async () => {
    const { submit } = renderTeam(makeBridge({ host: hostWithMeasuredHarnesses() }));
    await loaded();

    const card = await harnessCard();
    expect(radio(card, "Claude Code for principal").checked).toBe(true);
    expect(radio(card, "Kilo for worker").checked).toBe(true);

    const antigravity = radio(card, "Antigravity for principal");
    expect(antigravity.disabled).toBe(false);
    expect(antigravity.checked).toBe(false);
    fireEvent.click(antigravity);
    expect(submit).not.toHaveBeenCalled();
  });
});
