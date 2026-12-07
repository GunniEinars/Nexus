import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { ControlAction } from "../api/bridge";
import type { HostInfo, HostProfile, HostTool, HostToolCandidate, PendingDevice } from "../api/types";
import { ConnectionsView, harnessAvailability } from "./ConnectionsView";
import { CODEX_SECURITY_PROFILE } from "../connections/harnessStatus";
// @ts-ignore -- no node type declarations in this workspace; Vite resolves the ?raw suffix.
import connectionsCss from "./ConnectionsView.css?raw";

const GPU_NOTE = "AdapterRAM from Win32_VideoController is capped at 4 GB by the API; not a VRAM measurement";
const SHIM_PATH = "C:/Users/owner/AppData/Roaming/npm/kilo.cmd";
const HOSTILE = "<img src=x onerror=alert(1)>";

function candidate(path: string, over: Partial<HostToolCandidate> = {}): HostToolCandidate {
  return { path, auto_select: true, version: null, ...over };
}

function harness(over: Partial<HostTool> = {}): HostTool {
  return { role: "harness", found: [], selected: null, ...over };
}

function baseProfile(over: Partial<HostProfile> = {}): HostProfile {
  return {
    host_id: "h-0123456789abcdef0123",
    name: "Studio PC",
    discovered_utc: "2026-12-05T11:55:00Z",
    python: "C:/Python/python.exe",
    data_root: "C:/Users/owner/.dcc",
    hardware: {
      os: "Windows-11-10.0.26100",
      machine: "AMD64",
      logical_cpus: 16,
      ram_gb: 31.7,
      ram_available_gb: 12.4,
      gpus: [{ name: "NVIDIA RTX 4070", adapter_ram_gb: 12 }],
      gpu_note: GPU_NOTE,
    },
    tools: {
      claude: harness({
        found: [candidate("C:/tools/claude.exe", { version: "2.1.0" })],
        selected: "C:/tools/claude.exe",
        harness: "claude-code",
        adapter_manifest: true,
      }),
      codex: harness({
        found: [candidate("C:/tools/codex.exe", { version: "1.2.3" })],
        selected: "C:/tools/codex.exe",
        adapter_manifest: false,
      }),
      kilo: harness({
        found: [candidate(SHIM_PATH, { auto_select: false })],
        selected: null,
        harness: "kilo",
        adapter_manifest: true,
      }),
      ollama: {
        role: "local_runtime",
        found: [candidate("C:/Ollama/ollama.exe", { version: "0.6.2" })],
        selected: "C:/Ollama/ollama.exe",
        endpoint: "http://127.0.0.1:11434/api/version",
        service: { reachable: true, status: 200, version: "0.6.2", models_listed: 3 },
      },
      lms: {
        role: "local_runtime",
        found: [candidate("C:/Users/owner/.lmstudio/bin/lms.exe")],
        selected: "C:/Users/owner/.lmstudio/bin/lms.exe",
        endpoint: "http://127.0.0.1:1234/v1/models",
        service: { reachable: false, error: "URLError: connection refused" },
      },
      // An additional local runtime reported by the profile: present in the list but not installed.
      vllm: { role: "local_runtime", found: [], selected: null, endpoint: "http://127.0.0.1:8000/v1/models" },
      git: {
        role: "tool",
        found: [candidate("C:/Program Files/Git/cmd/git.exe", { version: "git version 2.47.0" })],
        selected: "C:/Program Files/Git/cmd/git.exe",
      },
    },
    notes: ["Discovery is read-only.", "Local workers wait for their runtime."],
    ...over,
  };
}

function hostInfo(profile: HostProfile | null, over: Partial<HostInfo> = {}): HostInfo {
  return {
    identity: {
      host_id: "h-0123456789abcdef0123",
      name: "studio",
      created_utc: "2026-01-01T00:00:00Z",
      resources: {
        max_parallel_workers: 6,
        local_inference: { max_ram_gb: 16, max_vram_gb: 8, allowed: true },
      },
    },
    profile,
    stale_hint: profile ? "run `dcc host discover` to refresh" : "not discovered yet",
    ...over,
  };
}

function makeBridge(host: HostInfo): FakeBridge {
  return new FakeBridge({ projects: [], snapshots: {}, events: {}, host });
}

/** Returns `original` the first time and `newer` after a rediscovery. */
class RecordingBridge extends FakeBridge {
  hostCalls = 0;
  private releaseControl: (() => void) | null = null;

  constructor(private original: HostInfo, private newer: HostInfo) {
    super({ projects: [], snapshots: {}, events: {} });
  }

  async host(): Promise<HostInfo> {
    this.hostCalls += 1;
    return this.hostCalls === 1 ? this.original : this.newer;
  }

  control(action: ControlAction, projectId?: string): Promise<string> {
    this.controls.push({ action, projectId });
    return new Promise<string>((resolve) => { this.releaseControl = () => resolve("ok"); });
  }

  release(): void {
    this.releaseControl?.();
  }
}

class RejectingBridge extends FakeBridge {
  hostCalls = 0;

  constructor(private info: HostInfo) {
    super({ projects: [], snapshots: {}, events: {} });
  }

  async host(): Promise<HostInfo> {
    this.hostCalls += 1;
    return this.info;
  }

  control(action: ControlAction, projectId?: string): Promise<string> {
    this.controls.push({ action, projectId });
    return Promise.reject(new Error("launcher refused discovery"));
  }
}

class FailingBridge extends FakeBridge {
  hostCalls = 0;

  constructor() {
    super({ projects: [], snapshots: {}, events: {} });
  }

  async host(): Promise<HostInfo> {
    this.hostCalls += 1;
    throw new Error("host unavailable");
  }
}

afterEach(cleanup);

describe("ConnectionsView", () => {
  it("renders this computer, hardware, harnesses, runtimes, git and notes", async () => {
    const bridge = makeBridge(hostInfo(baseProfile()));
    render(<ConnectionsView bridge={bridge} />);

    await screen.findByText("Studio PC");

    // This computer: name, short and full host id, hardware, data root, resource policy.
    expect(screen.getByText("h-012345")).toBeTruthy();
    expect(screen.getByText("h-0123456789abcdef0123")).toBeTruthy();
    expect(screen.getByText("Windows-11-10.0.26100")).toBeTruthy();
    expect(screen.getByText("AMD64")).toBeTruthy();
    expect(screen.getByText("16 logical CPUs")).toBeTruthy();
    expect(screen.getByText("31.7 GB total, 12.4 GB free")).toBeTruthy();
    expect(screen.getByText("NVIDIA RTX 4070 (12 GB)")).toBeTruthy();
    expect(screen.getByText(GPU_NOTE)).toBeTruthy();
    expect(screen.getByText("C:/Users/owner/.dcc")).toBeTruthy();
    const maxWorkers = screen.getByText("Max parallel workers").parentElement;
    expect(maxWorkers?.textContent).toContain("6");
    expect(screen.getByText("allowed")).toBeTruthy();
    expect(screen.getByText("16 GB")).toBeTruthy();
    expect(screen.getByText("8 GB")).toBeTruthy();
    expect(screen.getByText(/edited on the host, not here/i)).toBeTruthy();

    // Harnesses: adapter, no adapter, and a shim-only harness with its note.
    expect(screen.getAllByText("NEXUS can drive it").length).toBeGreaterThan(0);
    expect(screen.getAllByText("no adapter yet").length).toBeGreaterThan(0);
    expect(screen.getByText(SHIM_PATH)).toBeTruthy();
    expect(screen.getByText("script shim — reported only, never launched automatically")).toBeTruthy();

    // Runtimes: reachable with version/models, unreachable with error, not installed and not probed.
    expect(screen.getByText("0.6.2")).toBeTruthy();
    expect(screen.getByText("3 models")).toBeTruthy();
    expect(screen.getByText("reachable")).toBeTruthy();
    expect(screen.getByText("unreachable")).toBeTruthy();
    expect(screen.getByText("URLError: connection refused")).toBeTruthy();
    expect(screen.getByText("not installed")).toBeTruthy();
    expect(screen.getByText("not probed")).toBeTruthy();
    expect(screen.getByText(
      "NEXUS never starts local runtimes. A local worker waits until its runtime serves the model; there is no cloud fallback.",
    )).toBeTruthy();

    // Tools and notes.
    expect(screen.getByText("git version 2.47.0")).toBeTruthy();
    expect(screen.getByText("Discovery is read-only.")).toBeTruthy();
    expect(screen.getByText("Local workers wait for their runtime.")).toBeTruthy();
  });

  it("keeps the full path in a title on truncated harness and data-root paths (D8)", async () => {
    render(<ConnectionsView bridge={makeBridge(hostInfo(baseProfile()))} />);
    await screen.findByText("Studio PC");

    // Harness path column, its script shims, the data root and a harness research note.
    expect(screen.getByText("C:/tools/claude.exe").getAttribute("title")).toBe("C:/tools/claude.exe");
    expect(screen.getByText(SHIM_PATH).getAttribute("title")).toBe(SHIM_PATH);
    expect(screen.getByText("C:/Users/owner/.dcc").getAttribute("title")).toBe("C:/Users/owner/.dcc");

    const codexRow = screen.getByRole("region", { name: "Coding harnesses" })
      .querySelector('[data-harness="codex"]') as HTMLElement;
    const research = within(codexRow).getByText("docs/research/codex.md");
    expect(research.tagName.toLowerCase()).toBe("code");
    expect(research.getAttribute("title")).toBe("docs/research/codex.md");
  });

  it("does not repeat 'This computer' as the card subtitle (D12)", async () => {
    const named = baseProfile({ name: "This computer" });
    const { unmount } = render(<ConnectionsView bridge={makeBridge(hostInfo(named))} />);
    const card = await screen.findByRole("region", { name: "This computer" });
    expect(within(card).getAllByText("This computer")).toHaveLength(1);
    unmount();

    // The identity default is the same phrase: still no duplicated subtitle.
    const unnamed = baseProfile({ name: null });
    render(<ConnectionsView bridge={makeBridge(hostInfo(unnamed, {
      identity: { ...hostInfo(unnamed).identity!, name: "This computer" },
    }))} />);
    const second = await screen.findByRole("region", { name: "This computer" });
    expect(within(second).getAllByText("This computer")).toHaveLength(1);
  });

  it("shows a real computer name below the title", async () => {
    render(<ConnectionsView bridge={makeBridge(hostInfo(baseProfile({ name: "Studio PC" })))} />);
    const card = await screen.findByRole("region", { name: "This computer" });
    expect(within(card).getByText("Studio PC")).toBeTruthy();
  });

  it("gives the OS value its own class with space-only wrapping (D12)", async () => {
    const { container } = render(<ConnectionsView bridge={makeBridge(hostInfo(baseProfile()))} />);
    await screen.findByText("Studio PC");

    const os = screen.getByText("Windows-11-10.0.26100");
    expect(os.className).toBe("cv-os");
    // Every other fact keeps the generic break-anywhere rule.
    expect(container.querySelector("dd.cv-os")).toBeTruthy();
    expect(connectionsCss).toMatch(/\.cv-facts dd\.cv-os\s*\{[^}]*overflow-wrap:\s*normal/);
    expect(connectionsCss).toMatch(/\.cv-facts dd\.cv-os\s*\{[^}]*word-break:\s*normal/);
  });

  it("puts the discovery age and the one Rediscover action in the This-computer header (D12)", async () => {
    render(<ConnectionsView bridge={makeBridge(hostInfo(baseProfile()))} />);
    const card = await screen.findByRole("region", { name: "This computer" });

    const age = within(card).getByTestId("cv-staleness");
    expect(age.textContent).toMatch(/discovered \d+ (hours?|days?) ago/);
    expect(within(card).getByRole("button", { name: "Rediscover" })).toBeTruthy();
    // The harness detail reuses this same handler (R8E): a second control, one discovery path.
    expect(screen.getAllByRole("button", { name: "Rediscover" })).toHaveLength(2);
  });

  it("shows the discovery age and a stale warning for an old profile", async () => {
    const profile = baseProfile({ discovered_utc: "2020-01-01T00:00:00Z" });
    render(<ConnectionsView bridge={makeBridge(hostInfo(profile))} />);

    await screen.findByText("Studio PC");
    const marker = screen.getByTestId("cv-staleness");
    expect(marker.getAttribute("data-stale")).toBe("true");
    expect(marker.textContent).toMatch(/discovered \d+ days ago/);
    expect(within(marker).getByText("stale")).toBeTruthy();
    expect(within(marker).getByText(/dcc host discover/)).toBeTruthy();
  });

  it("calls host_discover once for a double click and reloads the profile", async () => {
    const bridge = new RecordingBridge(
      hostInfo(baseProfile({ name: "Old name" })),
      hostInfo(baseProfile({ name: "New name", discovered_utc: "2026-12-05T12:00:00Z" })),
    );
    render(<ConnectionsView bridge={bridge} />);
    await screen.findByText("Old name");

    const button = within(screen.getByRole("region", { name: "This computer" }))
      .getByRole("button", { name: "Rediscover" }) as HTMLButtonElement;
    fireEvent.click(button);
    fireEvent.click(button);

    expect(bridge.controls).toHaveLength(1);
    expect(bridge.controls[0].action).toBe("host_discover");
    expect(button.disabled).toBe(true);
    expect(button.textContent).toContain("Discovering…");

    await act(async () => { bridge.release(); });
    await screen.findByText("New name");

    expect(bridge.controls).toHaveLength(1);
    expect(bridge.hostCalls).toBe(2);
    expect(screen.queryByText("Old name")).toBeNull();
  });

  it("shows a rejected discovery as an alert and keeps the previous profile", async () => {
    const bridge = new RejectingBridge(hostInfo(baseProfile()));
    render(<ConnectionsView bridge={bridge} />);
    await screen.findByText("Studio PC");

    fireEvent.click(within(screen.getByRole("region", { name: "This computer" }))
      .getByRole("button", { name: "Rediscover" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("launcher refused discovery");
    expect(screen.getByText("Studio PC")).toBeTruthy();
    expect(bridge.hostCalls).toBe(1);
  });

  it("shows the empty state with a Rediscover button when no profile exists", async () => {
    const bridge = makeBridge(hostInfo(null, { identity: null }));
    render(<ConnectionsView bridge={bridge} />);

    expect(await screen.findByText("This computer has not been discovered yet")).toBeTruthy();
    const button = screen.getByRole("button", { name: "Rediscover" });
    fireEvent.click(button);
    await waitFor(() => expect(bridge.controls).toHaveLength(1));
    expect(bridge.controls[0].action).toBe("host_discover");
  });

  it("renders untrusted paths, versions and errors as text, never HTML", async () => {
    const profile = baseProfile({
      data_root: HOSTILE,
      hardware: {
        os: HOSTILE,
        machine: HOSTILE,
        logical_cpus: 4,
        gpus: null,
        gpu_note: HOSTILE,
      },
      tools: {
        claude: harness({
          found: [candidate(HOSTILE, { version: HOSTILE })],
          selected: HOSTILE,
          adapter_manifest: true,
        }),
        lms: {
          role: "local_runtime",
          found: [],
          selected: HOSTILE,
          endpoint: HOSTILE,
          service: { reachable: false, error: HOSTILE },
        },
        git: { role: "tool", found: [], selected: null },
      },
      notes: [HOSTILE],
    });
    const { container } = render(<ConnectionsView bridge={makeBridge(hostInfo(profile))} />);

    await screen.findByText("Studio PC");
    expect(screen.getAllByText(HOSTILE).length).toBeGreaterThan(0);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("[onerror]")).toBeNull();
  });

  it("shows an alert and a Retry button when host() fails", async () => {
    const bridge = new FailingBridge();
    render(<ConnectionsView bridge={bridge} />);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("host unavailable");
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(bridge.hostCalls).toBe(2));
  });
});

describe("ConnectionsView local models (D64)", () => {
  it("lists discovered models with fit and this host's qualification", async () => {
    const profile = baseProfile({ local_models: [{
  runtime: "lmstudio", model: "pub/coder", worker_model: "lmstudio/pub/coder", display: "Coder", params: "26B",
  architecture: "x", quantization: "Q4_K_M", size_bytes: 18e9, vision: true, tool_use: true, max_context: 131072,
  loaded: false, memory_estimate_gb: 20.7, fits_now: false, facts_source: "lms ls --json",
  qualification: { status: "untested" },
}, {
  runtime: "ollama", model: "qwen3:4b", worker_model: "ollama/qwen3:4b", display: "qwen3:4b", params: "4.0B",
  architecture: "qwen3", quantization: "Q4_K_M", size_bytes: 2.5e9, vision: false, tool_use: true, max_context: null,
  loaded: false, memory_estimate_gb: 5, fits_now: true, facts_source: "manifest",
  qualification: { status: "not_qualified", evidence: "EVIDENCE 2026-12-05" },
}] as HostProfile["local_models"] });
    render(<ConnectionsView bridge={makeBridge(hostInfo(profile))} />);
    const card = await screen.findByRole("region", { name: "Local models" });
    expect(within(card).getByText("lmstudio/pub/coder")).toBeTruthy();
    expect(within(card).getByText("does not fit in free RAM now")).toBeTruthy();
    expect(within(card).getByText("not qualified")).toBeTruthy();
    expect(within(card).getByText("untested")).toBeTruthy();
  });
});

// G6h/D84: pending mobile devices. Every device string is untrusted display text.
const PENDING_TITLE = "Mobile devices awaiting confirmation";
const PENDING_DEVICE: PendingDevice = {
  device_id: "dev-0123456789",
  name: "Pixel 9",
  projects: ["proj-alpha"],
  redeemed_utc: "2026-12-06T06:00:00Z",
  confirmation_code: "123456",
};

function pendingBridge(devices: PendingDevice[]): FakeBridge {
  return new FakeBridge({
    projects: [], snapshots: {}, events: {}, host: hostInfo(baseProfile()), remotePending: devices,
  });
}

function openConfirm(card: HTMLElement): void {
  fireEvent.click(within(card).getByRole("button", { name: "Confirm…" }));
}

describe("ConnectionsView pending mobile devices (G6h)", () => {
  it("lists a pending device with its name, redeem time, projects, code and the guidance", async () => {
    render(<ConnectionsView bridge={pendingBridge([PENDING_DEVICE])} />);

    const card = await screen.findByRole("region", { name: PENDING_TITLE });
    expect(within(card).getByText("Pixel 9")).toBeTruthy();
    expect(within(card).getByText("2026-12-06T06:00:00Z")).toBeTruthy();
    expect(within(card).getByText("Projects: proj-alpha")).toBeTruthy();
    expect(within(card).getByText("123456")).toBeTruthy();
    expect(within(card).getByText("Confirm only if the phone shows the same code")).toBeTruthy();

    // The card is the first card in the view so a waiting phone is not buried.
    const cards = document.querySelectorAll(".cv-card");
    expect(cards[0]?.getAttribute("aria-label")).toBe(PENDING_TITLE);
  });

  it("requires the inline confirmation step before calling confirm", async () => {
    const bridge = pendingBridge([PENDING_DEVICE]);
    render(<ConnectionsView bridge={bridge} />);

    const card = await screen.findByRole("region", { name: PENDING_TITLE });
    openConfirm(card);
    expect(bridge.remoteConfirms).toHaveLength(0);
    expect(within(card).getByText("Confirm Pixel 9 with code 123456?")).toBeTruthy();

    fireEvent.click(within(card).getByRole("button", { name: "Cancel" }));
    expect(bridge.remoteConfirms).toHaveLength(0);
    expect(within(card).getByRole("button", { name: "Confirm…" })).toBeTruthy();
  });

  it("confirms, records the call and leaves the device gone with a success message", async () => {
    const bridge = pendingBridge([PENDING_DEVICE]);
    render(<ConnectionsView bridge={bridge} />);

    const card = await screen.findByRole("region", { name: PENDING_TITLE });
    openConfirm(card);
    fireEvent.click(within(card).getByRole("button", { name: "Yes, confirm" }));

    const status = await screen.findByRole("status");
    expect(status.textContent).toBe("Pixel 9 is confirmed");
    expect(bridge.remoteConfirms).toEqual([{ deviceId: PENDING_DEVICE.device_id, code: "123456" }]);
    await waitFor(() => expect(screen.queryByRole("region", { name: PENDING_TITLE })).toBeNull());
  });

  it("shows exactly the wrong-code message on a mismatch", async () => {
    const bridge = pendingBridge([PENDING_DEVICE]);
    bridge.remoteConfirmError = { outcome: "mismatch", detail: "HTTP 409: no pending device with that id and code" };
    render(<ConnectionsView bridge={bridge} />);

    const card = await screen.findByRole("region", { name: PENDING_TITLE });
    openConfirm(card);
    fireEvent.click(within(card).getByRole("button", { name: "Yes, confirm" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe("The code does not match this device");
    expect(bridge.remoteConfirms).toHaveLength(1);
  });

  it("shows a failure with the CLI fallback hint", async () => {
    const bridge = pendingBridge([PENDING_DEVICE]);
    bridge.remoteConfirmError = { outcome: "failed", detail: "API unreachable: offline" };
    render(<ConnectionsView bridge={bridge} />);

    const card = await screen.findByRole("region", { name: PENDING_TITLE });
    openConfirm(card);
    fireEvent.click(within(card).getByRole("button", { name: "Yes, confirm" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("Could not confirm: API unreachable: offline");
    const code = within(alert).getByText("dcc remote confirm");
    expect(code.tagName.toLowerCase()).toBe("code");
    expect(alert.textContent).toContain("You can also confirm on this computer with dcc remote confirm.");
    expect(alert.textContent).not.toContain("`");
  });

  it("hides the card when nothing is pending", async () => {
    render(<ConnectionsView bridge={pendingBridge([])} />);
    await screen.findByText("Studio PC");

    expect(screen.queryByRole("region", { name: PENDING_TITLE })).toBeNull();
    expect(screen.queryByText("Confirm only if the phone shows the same code")).toBeNull();
  });

  it("shows pending devices before discovery and confirms them there", async () => {
    const bridge = new FakeBridge({
      projects: [], snapshots: {}, events: {},
      host: hostInfo(null, { identity: null }),
      remotePending: [PENDING_DEVICE],
    });
    render(<ConnectionsView bridge={bridge} />);

    expect(await screen.findByText("This computer has not been discovered yet")).toBeTruthy();
    const card = await screen.findByRole("region", { name: PENDING_TITLE });
    expect(within(card).getByText("Pixel 9")).toBeTruthy();
    expect(within(card).getByText("123456")).toBeTruthy();

    openConfirm(card);
    fireEvent.click(within(card).getByRole("button", { name: "Yes, confirm" }));

    const status = await screen.findByRole("status");
    expect(status.textContent).toBe("Pixel 9 is confirmed");
    expect(bridge.remoteConfirms).toHaveLength(1);
  });

  it("shows pending devices when host discovery fails", async () => {
    const bridge = new FailingBridge();
    bridge.pendingDevices.push(PENDING_DEVICE);
    render(<ConnectionsView bridge={bridge} />);

    expect(await screen.findByText("host unavailable")).toBeTruthy();
    const card = await screen.findByRole("region", { name: PENDING_TITLE });
    expect(within(card).getByText("Pixel 9")).toBeTruthy();
    expect(within(card).getByText("123456")).toBeTruthy();
    expect(within(card).getByRole("button", { name: "Confirm…" })).toBeTruthy();
  });


  it("labels a device that has no name", async () => {
    render(<ConnectionsView bridge={pendingBridge([{ ...PENDING_DEVICE, name: null, projects: null }])} />);
    const card = await screen.findByRole("region", { name: PENDING_TITLE });
    expect(within(card).getByText("Unnamed device")).toBeTruthy();
  });

  it("picks up a newly pending device on the 10 s refresh", async () => {
    vi.useFakeTimers();
    try {
      const bridge = pendingBridge([]);
      render(<ConnectionsView bridge={bridge} />);
      await act(async () => { await vi.advanceTimersByTimeAsync(0); });
      await act(async () => { await vi.advanceTimersByTimeAsync(0); });
      expect(screen.queryByRole("region", { name: PENDING_TITLE })).toBeNull();

      bridge.pendingDevices.push({
        ...PENDING_DEVICE, device_id: "dev-abcdef0123", name: "New phone", confirmation_code: "654321",
      });
      await act(async () => { await vi.advanceTimersByTimeAsync(10_000); });

      const card = screen.getByRole("region", { name: PENDING_TITLE });
      expect(within(card).getByText("New phone")).toBeTruthy();
      expect(within(card).getByText("654321")).toBeTruthy();
    } finally {
      vi.useRealTimers();
    }
  });

  it("renders a hostile device name as literal text, never HTML", async () => {
    const { container } = render(
      <ConnectionsView bridge={pendingBridge([{ ...PENDING_DEVICE, name: HOSTILE, projects: [HOSTILE] }])} />,
    );
    const card = await screen.findByRole("region", { name: PENDING_TITLE });
    expect(within(card).getByText(HOSTILE)).toBeTruthy();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("[onerror]")).toBeNull();
  });
});

// R3D: the coding-harness picture. The fixed table is shared with Team Builder through harnessAvailability().
function codingHarnessRow(card: HTMLElement, key: string): HTMLElement {
  const row = card.querySelector(`[data-harness="${key}"]`);
  if (!row) throw new Error(`missing coding harness row ${key}`);
  return row as HTMLElement;
}

const HARNESS_KEYS = ["kilo", "claude", "codex", "antigravity", "pi", "gemini", "opencode"];
const ACP_NOTE = "ACP: client implemented (R1D), integration pending";

describe("ConnectionsView coding harnesses (R3D)", () => {
  it("lists the fixed harness table and marks found integrated harnesses with their version", async () => {
    const profile = baseProfile({
      tools: {
        claude: harness({
          found: [candidate("C:/tools/claude.exe", { version: "2.1.0" })],
          selected: "C:/tools/claude.exe",
          harness: "claude-code",
          adapter_manifest: true,
        }),
        kilo: harness({
          found: [candidate("C:/tools/kilo.exe", { version: "7.8.40" })],
          selected: "C:/tools/kilo.exe",
          harness: "kilo",
          adapter_manifest: true,
        }),
      },
    });
    render(<ConnectionsView bridge={makeBridge(hostInfo(profile))} />);

    const card = await screen.findByRole("region", { name: "Coding harnesses" });
    for (const key of HARNESS_KEYS) expect(codingHarnessRow(card, key)).toBeTruthy();

    const claude = codingHarnessRow(card, "claude");
    expect(within(claude).getByText("Integrated")).toBeTruthy();
    expect(within(claude).getByText("2.1.0")).toBeTruthy();

    const kilo = codingHarnessRow(card, "kilo");
    expect(within(kilo).getByText("Integrated")).toBeTruthy();
    expect(within(kilo).getByText("7.8.40")).toBeTruthy();
    expect(within(kilo).getByText(ACP_NOTE)).toBeTruthy();
    const acpCode = within(kilo).getByText("kilo acp");
    expect(acpCode.tagName.toLowerCase()).toBe("code");
    expect(card.querySelector("a")).toBeNull();
  });

  it("treats a discovered script shim as found for the integration picture, not as a launchable executable", async () => {
    const profile = baseProfile({
      tools: {
        kilo: harness({
          found: [candidate(SHIM_PATH, { auto_select: false })],
          selected: null,
          harness: "kilo",
          adapter_manifest: true,
        }),
      },
    });
    render(<ConnectionsView bridge={makeBridge(hostInfo(profile))} />);

    const card = await screen.findByRole("region", { name: "Coding harnesses" });
    const kilo = codingHarnessRow(card, "kilo");
    expect(within(kilo).getByText("Integrated")).toBeTruthy();
    expect(within(kilo).getByText("unknown")).toBeTruthy();
    // The raw Harnesses table still reports that the shim is not the executable NEXUS would launch.
    expect(screen.getByText(SHIM_PATH)).toBeTruthy();
  });

  it("shows an integrated harness that was not found as not found on this computer", async () => {
    const profile = baseProfile({
      tools: {
        claude: harness({ found: [], selected: null, harness: "claude-code", adapter_manifest: true }),
      },
    });
    render(<ConnectionsView bridge={makeBridge(hostInfo(profile))} />);

    const card = await screen.findByRole("region", { name: "Coding harnesses" });
    const claude = codingHarnessRow(card, "claude");
    expect(within(claude).getByText("Not found on this computer")).toBeTruthy();
    expect(within(claude).getByText("unknown")).toBeTruthy();
    // The ACP fact stays visible even when the executable is missing.
    expect(within(codingHarnessRow(card, "kilo")).getByText(ACP_NOTE)).toBeTruthy();
  });

  it("shows Codex as not installed, or found without an adapter, with its research note as text", async () => {
    const missing = baseProfile({ tools: { codex: harness({ harness: "codex", adapter_manifest: false }) } });
    const { unmount } = render(<ConnectionsView bridge={makeBridge(hostInfo(missing))} />);

    let card = await screen.findByRole("region", { name: "Coding harnesses" });
    let codex = codingHarnessRow(card, "codex");
    expect(within(codex).getByText("Not installed — owner action required")).toBeTruthy();
    const missingNote = within(codex).getByText("docs/research/codex.md");
    expect(missingNote.tagName.toLowerCase()).toBe("code");
    expect(card.querySelector("a")).toBeNull();
    unmount();

    const found = baseProfile(); // the default fixture reports a selected Codex executable
    render(<ConnectionsView bridge={makeBridge(hostInfo(found))} />);
    card = await screen.findByRole("region", { name: "Coding harnesses" });
    codex = codingHarnessRow(card, "codex");
    expect(within(codex).getByText("Found, no adapter yet")).toBeTruthy();
    expect(within(codex).getByText("1.2.3")).toBeTruthy();
    expect(within(codex).getByText("docs/research/codex.md")).toBeTruthy();
  });

  it("shows Antigravity as not installed and Pi as research only, each with its note path", async () => {
    render(<ConnectionsView bridge={makeBridge(hostInfo(baseProfile()))} />);

    const card = await screen.findByRole("region", { name: "Coding harnesses" });
    const antigravity = codingHarnessRow(card, "antigravity");
    expect(within(antigravity).getByText("Not installed — owner action required")).toBeTruthy();
    expect(within(antigravity).getByText("docs/research/antigravity.md")).toBeTruthy();

    const pi = codingHarnessRow(card, "pi");
    expect(within(pi).getByText("Research only (D71)")).toBeTruthy();
    expect(within(pi).getByText("docs/research/lightweight-harnesses.md")).toBeTruthy();
    expect(card.querySelector("a")).toBeNull();
  });

  it("shows gemini and opencode as found or not found without an adapter", async () => {
    const profile = baseProfile({
      tools: {
        gemini: harness({
          found: [candidate("C:/tools/gemini.exe", { version: "1.0.0" })],
          selected: "C:/tools/gemini.exe",
          harness: "gemini",
          adapter_manifest: false,
        }),
      },
    });
    render(<ConnectionsView bridge={makeBridge(hostInfo(profile))} />);

    const card = await screen.findByRole("region", { name: "Coding harnesses" });
    expect(within(codingHarnessRow(card, "gemini")).getByText("Found — no adapter")).toBeTruthy();
    expect(within(codingHarnessRow(card, "gemini")).getByText("1.0.0")).toBeTruthy();
    expect(within(codingHarnessRow(card, "opencode")).getByText("Not found — no adapter")).toBeTruthy();
  });

  it("still lists every row with unknown status when discovery has not run", async () => {
    render(<ConnectionsView bridge={makeBridge(hostInfo(null, { identity: null }))} />);

    expect(await screen.findByText("This computer has not been discovered yet")).toBeTruthy();
    const card = screen.getByRole("region", { name: "Coding harnesses" });
    for (const key of HARNESS_KEYS) {
      const row = codingHarnessRow(card, key);
      expect(within(row).getAllByText("unknown").length).toBeGreaterThan(0);
    }
    expect(within(card).getByText("dcc host discover").tagName.toLowerCase()).toBe("code");
    expect(card.textContent).toContain("Discovery has not run");
  });

  it("renders an untrusted discovered version as text, never HTML", async () => {
    const profile = baseProfile({
      tools: {
        claude: harness({
          found: [candidate("C:/tools/claude.exe", { version: HOSTILE })],
          selected: "C:/tools/claude.exe",
          harness: "claude-code",
          adapter_manifest: true,
        }),
      },
    });
    const { container } = render(<ConnectionsView bridge={makeBridge(hostInfo(profile))} />);

    const card = await screen.findByRole("region", { name: "Coding harnesses" });
    expect(within(card).getByText(HOSTILE)).toBeTruthy();
    expect(card.querySelector("a")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("[onerror]")).toBeNull();
  });
});

// R8E: measured per-harness detail for Antigravity and Codex (AUTH8 §3). Fixture values from the mission
// (real host data, 2026-12-06). `status`/`qualified` are not in the HostTool type yet, so the fixtures assert.
const ANTIGRAVITY_PATH = "C:/Users/owner/.nexus-tools/agy/1.5.25/agy.exe";
const CODEX_PATH = "C:/Users/owner/.nexus-tools/codex/codex.exe";
const ANTIGRAVITY_STATUS = {
  state: "signed_in",
  auth_route: "personal_google_oauth",
  quota: [{
    pool: "Gemini Models",
    limit: "Weekly Limit Remaining",
    remaining_pct: 100.0,
    resets_utc: "2026-12-13T18:23:41Z",
  }],
  models: [{ id: "gemini-4-hydrogen-high", label: "Gemini 4 Hydrogen (High)" }],
  reasoning_profiles: ["high", "low", "medium", "xhigh"],
  billing: { authorized: "personal Google OAuth", enforced: ["useG1Credits:false per session"] },
};
const CODEX_STATUS = {
  state: "not_signed_in",
  auth_route: "none",
  quota: null,
  models: null,
  notes: "Codex is not installed; installing it needs an owner decision.",
  billing: { authorized: "unknown", enforced: [] },
};

function harnessDetailProfile(): HostProfile {
  return baseProfile({
    tools: {
      antigravity: {
        role: "harness",
        found: [candidate(ANTIGRAVITY_PATH, { version: "1.5.25" })],
        selected: ANTIGRAVITY_PATH,
        harness: "antigravity",
        adapter_manifest: false,
        qualified: true,
        status: ANTIGRAVITY_STATUS,
      } as HostTool,
      codex: {
        role: "harness",
        found: [candidate(CODEX_PATH, { version: "0.174.0" })],
        selected: CODEX_PATH,
        harness: "codex",
        adapter_manifest: false,
        qualified: false,
        status: CODEX_STATUS,
      } as HostTool,
    },
  });
}

describe("ConnectionsView per-harness detail (R8E)", () => {
  it("renders Antigravity and Codex from the fixture host profile", async () => {
    render(<ConnectionsView bridge={makeBridge(hostInfo(harnessDetailProfile()))} />);

    const card = await screen.findByRole("region", { name: "Harness detail" });
    const antigravity = within(card).getByRole("region", { name: "Antigravity" });
    expect(within(antigravity).getByText("signed_in")).toBeTruthy();
    expect(within(antigravity).getByText("personal_google_oauth")).toBeTruthy();
    expect(within(antigravity).getByText("1.5.25")).toBeTruthy();
    expect(within(antigravity).getByText(ANTIGRAVITY_PATH)).toBeTruthy();
    expect(within(antigravity).getByText("qualified")).toBeTruthy();
    expect(within(antigravity).getByText(
      "Runs at Low integrity under restricted-workers (verified 2026-12-06)",
    )).toBeTruthy();

    // Quota: pool, limit, remaining and the reset in both local time and UTC.
    expect(within(antigravity).getByText("Gemini Models")).toBeTruthy();
    expect(within(antigravity).getByText("Weekly Limit Remaining")).toBeTruthy();
    expect(within(antigravity).getByText("100%")).toBeTruthy();
    expect(within(antigravity).getByText("2026-12-13 18:23 UTC")).toBeTruthy();
    expect(within(antigravity).getByText(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2} local$/)).toBeTruthy();

    // Models and reasoning profiles.
    expect(within(antigravity).getByText("gemini-4-hydrogen-high")).toBeTruthy();
    expect(within(antigravity).getByText("Gemini 4 Hydrogen (High)")).toBeTruthy();
    expect(within(antigravity).getByText("xhigh")).toBeTruthy();

    // Billing.
    expect(within(antigravity).getByText("personal Google OAuth")).toBeTruthy();
    expect(within(antigravity).getByText("useG1Credits:false per session")).toBeTruthy();

    // Codex before login: the documented owner action, and no session for quota or models.
    const codex = within(card).getByRole("region", { name: "Codex" });
    expect(within(codex).getByText("not_signed_in")).toBeTruthy();
    expect(within(codex).getByText(/sign in: see docs\/operations\/OWNER_LOGIN_HARNESSES\.md/)).toBeTruthy();
    expect(within(codex).getAllByText("not reported without a session")).toHaveLength(2);
    expect(within(codex).getByText(CODEX_SECURITY_PROFILE)).toBeTruthy();
    expect(within(codex).getByText("draft, not yet qualified")).toBeTruthy();

    // The login path is plain text; nothing is opened and no install or sign-in control exists.
    const loginPath = within(card).getByText("docs/operations/OWNER_LOGIN_HARNESSES.md");
    expect(loginPath.tagName.toLowerCase()).toBe("code");
    expect(card.querySelector("a")).toBeNull();
    expect(within(card).queryByRole("button", { name: /install|sign in|log in/i })).toBeNull();
  });

  it("calls host_discover once from the harness-detail Rediscover control, without a second path", async () => {
    const bridge = new RecordingBridge(hostInfo(harnessDetailProfile()), hostInfo(harnessDetailProfile()));
    render(<ConnectionsView bridge={bridge} />);

    const card = await screen.findByRole("region", { name: "Harness detail" });
    const button = within(card).getByRole("button", { name: "Rediscover" }) as HTMLButtonElement;
    fireEvent.click(button);
    fireEvent.click(button);

    expect(bridge.controls).toHaveLength(1);
    expect(bridge.controls[0].action).toBe("host_discover");
    expect(button.disabled).toBe(true);

    await act(async () => { bridge.release(); });
    await waitFor(() => expect(button.disabled).toBe(false));
    expect(bridge.controls).toHaveLength(1);
  });

  it("shows not reported for missing detail fields rather than guessing", async () => {
    const profile = baseProfile({ tools: {} });
    render(<ConnectionsView bridge={makeBridge(hostInfo(profile))} />);

    const card = await screen.findByRole("region", { name: "Harness detail" });
    const antigravity = within(card).getByRole("region", { name: "Antigravity" });
    expect(within(antigravity).getAllByText("not reported").length).toBeGreaterThan(0);
    expect(within(antigravity).getByText("not found")).toBeTruthy();
    expect(within(antigravity).getByText("install (owner decision)")).toBeTruthy();

    // Untrusted status text (if any) is never turned into markup.
    const { container } = render(<ConnectionsView bridge={makeBridge(hostInfo(baseProfile({
      tools: {
        antigravity: {
          role: "harness", found: [], selected: null,
          status: { state: HOSTILE, auth_route: HOSTILE, quota: [], models: [], billing: {} },
        } as unknown as HostTool,
      },
    })))} />);
    expect(await screen.findAllByText(HOSTILE)).not.toHaveLength(0);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("[onerror]")).toBeNull();
  });
});


describe("harnessAvailability (R3D pure status function)", () => {
  it("returns the documented static rows in display order", () => {
    expect(harnessAvailability(null).map((row) => row.key)).toEqual(HARNESS_KEYS);
  });

  it("marks only Kilo and Claude Code as selectable role harnesses", () => {
    const rows = harnessAvailability(hostInfo(baseProfile()));
    expect(rows.filter((row) => row.selectable).map((row) => row.key)).toEqual(["kilo", "claude"]);
    expect(rows.filter((row) => !row.selectable).map((row) => row.key))
      .toEqual(["codex", "antigravity", "pi", "gemini", "opencode"]);
  });

  it("uses unknown status and no version for every row before discovery", () => {
    for (const row of harnessAvailability(null)) {
      expect(row.status).toBe("unknown");
      expect(row.version).toBeNull();
      expect(row.found).toBeNull();
    }
  });
});

// R11D/D97: the seven harness status levels, each with its state badge and detail. Present on the harness entry,
// the card lists every level separately and never collapses them into one "ready".
const D97_LEVELS = [
  { key: "installed", label: "Installed", state: "yes", detail: "installed, version 0.174.0" },
  { key: "authenticated", label: "Authenticated", state: "yes", detail: "auth route chatgpt" },
  { key: "entitlement_verified", label: "Entitlement verified", state: "unverified",
    detail: "entitlement verified only as the route; quota not verified" },
  { key: "execution_compatible", label: "Execution compatible", state: "blocked",
    detail: "Codex sandbox backend disabled on this host" },
  { key: "security_profile_compatible", label: "Security-profile compatible", state: "no",
    detail: "security profile mode0 is not in the qualified profiles" },
  { key: "operationally_qualified", label: "Operationally qualified", state: "no",
    detail: "not operationally qualified: prerequisite not yes: execution_compatible" },
  { key: "host_blocked", label: "Blocked by host limitation", state: "yes",
    detail: "Codex sandbox backend disabled on this host" },
];

const LEVEL_TONE: Record<string, string> = { yes: "emerald", no: "slate", unverified: "amber", blocked: "violet" };

function levelsProfile(withLevels: boolean): HostProfile {
  return baseProfile({
    tools: {
      codex: {
        role: "harness",
        found: [candidate(CODEX_PATH, { version: "0.174.0" })],
        selected: CODEX_PATH,
        harness: "codex",
        adapter_manifest: false,
        qualified: false,
        status: withLevels ? { ...CODEX_STATUS, levels: D97_LEVELS } : { ...CODEX_STATUS },
      } as unknown as HostTool,
    },
  });
}

describe("ConnectionsView harness status levels (R11D/D97)", () => {
  it("lists all seven levels in order, each with its state tone and detail text", async () => {
    render(<ConnectionsView bridge={makeBridge(hostInfo(levelsProfile(true)))} />);

    const card = await screen.findByRole("region", { name: "Harness detail" });
    const codex = within(card).getByRole("region", { name: "Codex" });
    expect(within(codex).getByText("Status levels")).toBeTruthy();

    const rows = Array.from(codex.querySelectorAll<HTMLElement>("[data-level]"));
    expect(rows.map((row) => row.getAttribute("data-level"))).toEqual(D97_LEVELS.map((level) => level.key));
    expect(rows.map((row) => row.querySelector("th")?.textContent)).toEqual(D97_LEVELS.map((level) => level.label));

    // All four states appear, each on its documented Signal 2 tone, with the detail as real text.
    for (const row of rows) {
      const expected = D97_LEVELS.find((level) => level.key === row.getAttribute("data-level"))!;
      const chip = row.querySelector<HTMLElement>(".state-chip")!;
      expect(chip.className).toContain(`tone-${LEVEL_TONE[expected.state]}`);
      expect(chip.textContent).toBe(expected.state);
      expect(row.textContent).toContain(expected.detail);
    }
    const states = new Set(rows.map((row) => row.querySelector(".state-chip")?.textContent));
    expect(states).toEqual(new Set(["yes", "no", "unverified", "blocked"]));

    // Never collapsed into one "ready" label.
    expect(within(codex).queryByText(/^ready$/i)).toBeNull();
  });

  it("renders an explicit unknown level row when levels are absent (R21A)", async () => {
    render(<ConnectionsView bridge={makeBridge(hostInfo(levelsProfile(false)))} />);

    const card = await screen.findByRole("region", { name: "Harness detail" });
    const codex = within(card).getByRole("region", { name: "Codex" });
    expect(within(codex).getByRole("heading", { name: "Status levels" })).toBeTruthy();

    // R21A: an absent level list is an explicit unknown row, never an empty table.
    const rows = Array.from(codex.querySelectorAll<HTMLElement>("[data-level]"));
    expect(rows).toHaveLength(1);
    expect(rows[0].getAttribute("data-level")).toBe("unknown");
    expect(rows[0].querySelector(".state-chip")?.textContent).toBe("unknown");
    expect(rows[0].querySelector(".cv-level-detail")?.textContent).toContain("not probed");

    // The existing measured detail is unchanged.
    expect(within(codex).getByText("not_signed_in")).toBeTruthy();
    expect(within(codex).getByText(/sign in: see docs\/operations\/OWNER_LOGIN_HARNESSES\.md/)).toBeTruthy();
    expect(within(codex).getByText(CODEX_SECURITY_PROFILE)).toBeTruthy();
  });
});
