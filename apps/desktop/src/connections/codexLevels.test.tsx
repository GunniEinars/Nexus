// R21A regression: the Codex card must state its status levels even when the host profile carries none. The
// 2026-12-07 checkpoint found the card rendering no `tr[data-level]` rows at all.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { HostInfo, HostProfile, HostTool } from "../api/types";
import { ConnectionsView } from "../views/ConnectionsView";

const CODEX_PATH = "C:/Users/owner/.nexus-tools/codex/codex.exe";

/** `status` and `qualified` are measured host-profile fields the workspace type does not declare yet. */
type CodexTool = HostTool & { status?: Record<string, unknown>; qualified?: boolean };

function codexEntry(over: Partial<CodexTool> = {}): CodexTool {
  return {
    role: "harness",
    found: [{ path: CODEX_PATH, auto_select: true, version: "0.174.0" }],
    selected: CODEX_PATH,
    harness: "codex",
    adapter_manifest: false,
    qualified: false,
    status: {
      state: "not_signed_in",
      auth_route: "none",
      quota: null,
      models: null,
      billing: { authorized: "unknown", enforced: [] },
    },
    ...over,
  };
}

function profile(tools: Record<string, HostTool>): HostProfile {
  return {
    host_id: "h-0123456789abcdef0123",
    name: "Studio PC",
    discovered_utc: "2026-12-07T10:00:00Z",
    python: "C:/Python/python.exe",
    data_root: "C:/Users/owner/.dcc",
    hardware: { os: "Windows-11-10.0.26100", machine: "AMD64", logical_cpus: 16, gpus: null },
    tools,
    notes: [],
  };
}

function host(p: HostProfile): HostInfo {
  return { identity: null, profile: p, stale_hint: "run `dcc host discover` to refresh" };
}

function renderWith(p: HostProfile) {
  const bridge = new FakeBridge({ projects: [], snapshots: {}, events: {}, host: host(p) });
  return render(<ConnectionsView bridge={bridge} />);
}

afterEach(cleanup);

describe("ConnectionsView Codex status levels (R21A)", () => {
  it("renders an explicit unknown row for a partial Codex profile with no levels", async () => {
    const { container } = renderWith(profile({ codex: codexEntry() }));
    const card = await screen.findByRole("region", { name: "Harness detail" });
    const codex = card.querySelector("section[data-harness-detail='codex']") as HTMLElement;
    expect(codex).toBeTruthy();

    const rows = Array.from(codex.querySelectorAll<HTMLElement>("tr[data-level]"));
    expect(rows).toHaveLength(1);
    expect(rows[0].getAttribute("data-level")).toBe("unknown");
    expect(rows[0].querySelector(".state-chip")?.textContent).toBe("unknown");
    expect(rows[0].querySelector(".cv-level-detail")?.textContent).toContain("not probed");
    expect(container.querySelector("img")).toBeNull();
  });

  it("renders an explicit unknown row when discovery reports no Codex entry at all", async () => {
    renderWith(profile({}));
    const card = await screen.findByRole("region", { name: "Harness detail" });
    const codex = card.querySelector("section[data-harness-detail='codex']") as HTMLElement;

    const rows = Array.from(codex.querySelectorAll<HTMLElement>("tr[data-level]"));
    expect(rows).toHaveLength(1);
    expect(rows[0].getAttribute("data-level")).toBe("unknown");
  });

  it("still renders every reported level on the legitimate path (D26)", async () => {
    renderWith(profile({
      codex: codexEntry({
        status: {
          state: "signed_in",
          auth_route: "chatgpt",
          quota: null,
          models: null,
          billing: { authorized: "chatgpt", enforced: [] },
          levels: [{ key: "installed", label: "Installed", state: "yes", detail: "installed, version 0.174.0" }],
        },
      }),
    }));
    const card = await screen.findByRole("region", { name: "Harness detail" });
    const codex = card.querySelector("section[data-harness-detail='codex']") as HTMLElement;

    const rows = Array.from(codex.querySelectorAll<HTMLElement>("tr[data-level]"));
    expect(rows.map((row) => row.getAttribute("data-level"))).toEqual(["installed"]);
    expect(rows[0].querySelector(".state-chip")?.textContent).toBe("yes");
  });
});
