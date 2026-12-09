// R22A/D123: Settings → Service keys. Renders one row per service, saves a key through the launcher and clears the
// field, surfaces the launcher's error text on failure, and removes a stored key. The key must never appear in the
// rendered DOM after saving. Every call goes through the FakeBridge; no launcher or API is called.
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { FakeBridge } from "../api/bridge";
import type { CredentialService } from "../api/types";
import { SERVICE_KEYS_UNAVAILABLE, ServiceKeys } from "./ServiceKeys";

const SECRET = "sk-test-value-should-never-be-rendered";

const DEEPSEEK: CredentialService = {
  name: "deepseek",
  label: "DeepSeek API",
  used_by: "Kilo workers on deepseek/* models",
  env: "DEEPSEEK_API_KEY",
  url: "https://platform.deepseek.com/api_keys",
  present: true,
  set_utc: "2026-12-07T23:12:13Z",
};

const GROQ: CredentialService = {
  name: "groq",
  label: "Groq (GroqCloud)",
  used_by: "the NEXUS inference guard (free-only policy, D113)",
  env: null,
  url: "https://console.groq.com/keys",
  present: false,
  set_utc: null,
};

function bridgeWith(services: CredentialService[]): FakeBridge {
  // Fresh rows per test: the fake mutates presence on save/remove.
  return new FakeBridge({
    projects: [], snapshots: {}, events: {}, credentialServicesInfo: services.map((s) => ({ ...s })),
  });
}

function rowFor(label: string): HTMLElement {
  return screen.getByText(label).closest("tr") as HTMLElement;
}

afterEach(cleanup);

describe("ServiceKeys", () => {
  it("renders one row per service with its label, use, status and create link", async () => {
    const { container } = render(<ServiceKeys bridge={bridgeWith([DEEPSEEK, GROQ])} />);

    expect(await screen.findByText("DeepSeek API")).toBeTruthy();
    expect(screen.getByText("Groq (GroqCloud)")).toBeTruthy();
    expect(screen.getByText(DEEPSEEK.used_by)).toBeTruthy();
    expect(screen.getByText(GROQ.used_by)).toBeTruthy();
    expect(within(rowFor("DeepSeek API")).getByText("Saved 2026-12-07T23:12:13Z")).toBeTruthy();
    expect(within(rowFor("Groq (GroqCloud)")).getByText("Not set")).toBeTruthy();
    expect(screen.getByText(DEEPSEEK.url)).toBeTruthy();
    expect(screen.getByText(GROQ.url)).toBeTruthy();

    // One password field per service, never echoed and not autocompleted.
    const inputs = [...container.querySelectorAll<HTMLInputElement>("input[type=password]")];
    expect(inputs).toHaveLength(2);
    for (const input of inputs) {
      expect(input.type).toBe("password");
      expect(input.autocomplete).toBe("off");
      expect(input.value).toBe("");
    }
    expect(screen.getByLabelText("DeepSeek API key")).toBeTruthy();
    expect(screen.getByLabelText("Groq (GroqCloud) key")).toBeTruthy();
  });

  it("saves a key through the launcher, clears the field and refreshes the row", async () => {
    const bridge = bridgeWith([DEEPSEEK, GROQ]);
    const { container } = render(<ServiceKeys bridge={bridge} />);

    const input = (await screen.findByLabelText("Groq (GroqCloud) key")) as HTMLInputElement;
    fireEvent.change(input, { target: { value: SECRET } });
    expect(input.value).toBe(SECRET);

    fireEvent.click(screen.getByRole("button", { name: "Save Groq (GroqCloud)" }));

    await waitFor(() => expect(bridge.setCredentialCalls).toEqual([{ name: "groq", secret: SECRET }]));
    // The field is cleared as soon as Save is pressed and the row reloads from the launcher.
    expect(input.value).toBe("");
    await waitFor(() => expect(within(rowFor("Groq (GroqCloud)")).getByText(/^Saved /)).toBeTruthy());

    // The key is never rendered as text anywhere in the document.
    expect(screen.queryByText(SECRET)).toBeNull();
    expect(container.textContent ?? "").not.toContain(SECRET);
  });

  it("keeps the key out of browser storage after a save (R22GO)", async () => {
    localStorage.setItem("nexus.unrelated", "kept");                    // legitimate storage use is untouched
    const bridge = bridgeWith([DEEPSEEK, GROQ]);
    render(<ServiceKeys bridge={bridge} />);

    const input = (await screen.findByLabelText("Groq (GroqCloud) key")) as HTMLInputElement;
    fireEvent.change(input, { target: { value: SECRET } });
    fireEvent.click(screen.getByRole("button", { name: "Save Groq (GroqCloud)" }));
    await waitFor(() => expect(bridge.setCredentialCalls).toHaveLength(1));
    await waitFor(() => expect(within(rowFor("Groq (GroqCloud)")).getByText(/^Saved /)).toBeTruthy());

    for (const store of [localStorage, sessionStorage]) {
      for (let i = 0; i < store.length; i++) {
        const k = store.key(i) ?? "";
        expect(k).not.toContain(SECRET);
        expect(store.getItem(k) ?? "").not.toContain(SECRET);
      }
    }
    expect(document.cookie).not.toContain(SECRET);
    expect(localStorage.getItem("nexus.unrelated")).toBe("kept");
    localStorage.removeItem("nexus.unrelated");
  });

  it("shows the launcher's error text when saving fails, and clears the field", async () => {
    const bridge = bridgeWith([DEEPSEEK, GROQ]);
    bridge.credentialSetErrors.groq = "the key is empty, too long or has line breaks";
    const { container } = render(<ServiceKeys bridge={bridge} />);

    const input = (await screen.findByLabelText("Groq (GroqCloud) key")) as HTMLInputElement;
    fireEvent.change(input, { target: { value: SECRET } });
    fireEvent.click(screen.getByRole("button", { name: "Save Groq (GroqCloud)" }));

    expect(await screen.findByRole("alert")).toHaveProperty(
      "textContent", "the key is empty, too long or has line breaks");
    expect(input.value).toBe("");
    expect(container.textContent ?? "").not.toContain(SECRET);
    // A failure did not clear the stored key of the other service.
    expect(within(rowFor("DeepSeek API")).getByText("Saved 2026-12-07T23:12:13Z")).toBeTruthy();
  });

  it("removes a stored key and refreshes the list", async () => {
    const bridge = bridgeWith([DEEPSEEK, GROQ]);
    render(<ServiceKeys bridge={bridge} />);

    await screen.findByText("DeepSeek API");
    fireEvent.click(screen.getByRole("button", { name: "Remove DeepSeek API" }));

    await waitFor(() => expect(bridge.removeCredentialCalls).toEqual(["deepseek"]));
    await waitFor(() => expect(within(rowFor("DeepSeek API")).getByText("Not set")).toBeTruthy());
    // Nothing was removed for the other service.
    expect(within(rowFor("Groq (GroqCloud)")).getByText("Not set")).toBeTruthy();
  });

  it("does not call the launcher for an empty key", async () => {
    const bridge = bridgeWith([DEEPSEEK, GROQ]);
    render(<ServiceKeys bridge={bridge} />);

    await screen.findByText("Groq (GroqCloud)");
    fireEvent.click(screen.getByRole("button", { name: "Save Groq (GroqCloud)" }));

    expect(await screen.findByRole("alert")).toHaveProperty("textContent", "enter a key before saving");
    expect(bridge.setCredentialCalls).toHaveLength(0);
  });

  it("shows service keys not available when the launcher cannot list them", async () => {
    const bridge = bridgeWith([]);
    bridge.credentialServices = async () => { throw new Error("no promoted DCC runtime (bin/launcher.json missing)"); };
    render(<ServiceKeys bridge={bridge} />);

    expect(await screen.findByText(SERVICE_KEYS_UNAVAILABLE)).toBeTruthy();
    expect(screen.getByRole("alert")).toHaveProperty("textContent",
      "no promoted DCC runtime (bin/launcher.json missing)");
  });
});
