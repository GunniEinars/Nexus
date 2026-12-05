import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import {
  applyPreferences,
  loadApiAutostart,
  loadMotion,
  loadTheme,
  saveApiAutostart,
  saveMotion,
  saveTheme,
  usePreferences,
} from "./preferences";

class FakeStorage implements Storage {
  private values = new Map<string, string>();

  get length(): number {
    return this.values.size;
  }

  clear(): void {
    this.values.clear();
  }

  getItem(key: string): string | null {
    return this.values.has(key) ? (this.values.get(key) as string) : null;
  }

  key(index: number): string | null {
    return [...this.values.keys()][index] ?? null;
  }

  removeItem(key: string): void {
    this.values.delete(key);
  }

  setItem(key: string, value: string): void {
    this.values.set(key, String(value));
  }
}

/** Every method throws, like a browser that denies storage to the embedded page. */
const throwingStorage: Storage = {
  get length(): number {
    throw new Error("storage denied");
  },
  clear() {
    throw new Error("storage denied");
  },
  getItem() {
    throw new Error("storage denied");
  },
  key() {
    throw new Error("storage denied");
  },
  removeItem() {
    throw new Error("storage denied");
  },
  setItem() {
    throw new Error("storage denied");
  },
};

afterEach(() => {
  cleanup();
  delete document.documentElement.dataset.theme;
  delete document.documentElement.dataset.motion;
});

describe("preference defaults", () => {
  it("defaults to the dark theme and system motion with empty or no storage", () => {
    const storage = new FakeStorage();
    expect(loadTheme(storage)).toBe("dark");
    expect(loadMotion(storage)).toBe("system");
    expect(loadTheme(null)).toBe("dark");
    expect(loadMotion(null)).toBe("system");
  });
});

describe("preference round-trip", () => {
  it("saves and loads both themes under the documented keys", () => {
    const storage = new FakeStorage();
    saveTheme("light", storage);
    expect(storage.getItem("dcc-theme")).toBe("light");
    expect(loadTheme(storage)).toBe("light");
    saveTheme("dark", storage);
    expect(storage.getItem("dcc-theme")).toBe("dark");
    expect(loadTheme(storage)).toBe("dark");
  });

  it("saves and loads both motion preferences under the documented keys", () => {
    const storage = new FakeStorage();
    saveMotion("reduce", storage);
    expect(storage.getItem("dcc-motion")).toBe("reduce");
    expect(loadMotion(storage)).toBe("reduce");
    saveMotion("system", storage);
    expect(storage.getItem("dcc-motion")).toBe("system");
    expect(loadMotion(storage)).toBe("system");
  });
});

describe("invalid stored values", () => {
  it("falls back to the defaults instead of trusting a bad theme or motion value", () => {
    const storage = new FakeStorage();
    storage.setItem("dcc-theme", "solarized");
    storage.setItem("dcc-motion", "sometimes");
    expect(loadTheme(storage)).toBe("dark");
    expect(loadMotion(storage)).toBe("system");
    storage.setItem("dcc-theme", "LIGHT");
    expect(loadTheme(storage)).toBe("dark");
  });
});

describe("unavailable storage", () => {
  it("never throws when reads or writes are denied", () => {
    expect(() => loadTheme(throwingStorage)).not.toThrow();
    expect(() => loadMotion(throwingStorage)).not.toThrow();
    expect(() => saveTheme("light", throwingStorage)).not.toThrow();
    expect(() => saveMotion("reduce", throwingStorage)).not.toThrow();
    expect(loadTheme(throwingStorage)).toBe("dark");
    expect(loadMotion(throwingStorage)).toBe("system");
  });
});

describe("API auto-start preference", () => {
  it("defaults to on with empty or no storage", () => {
    const storage = new FakeStorage();
    expect(loadApiAutostart(storage)).toBe(true);
    expect(loadApiAutostart(null)).toBe(true);
  });

  it("is off only for the explicit stored value", () => {
    const storage = new FakeStorage();
    storage.setItem("dcc-api-autostart", "off");
    expect(loadApiAutostart(storage)).toBe(false);
    storage.setItem("dcc-api-autostart", "on");
    expect(loadApiAutostart(storage)).toBe(true);
    storage.setItem("dcc-api-autostart", "sometimes");
    expect(loadApiAutostart(storage)).toBe(true);
  });

  it("round-trips through the documented key", () => {
    const storage = new FakeStorage();
    saveApiAutostart(false, storage);
    expect(storage.getItem("dcc-api-autostart")).toBe("off");
    expect(loadApiAutostart(storage)).toBe(false);
    saveApiAutostart(true, storage);
    expect(storage.getItem("dcc-api-autostart")).toBe("on");
    expect(loadApiAutostart(storage)).toBe(true);
  });

  it("stays on and never throws when storage is denied", () => {
    expect(() => loadApiAutostart(throwingStorage)).not.toThrow();
    expect(() => saveApiAutostart(false, throwingStorage)).not.toThrow();
    expect(loadApiAutostart(throwingStorage)).toBe(true);
  });
});

describe("applyPreferences", () => {
  it("sets data-theme and sets or removes data-motion", () => {
    const root = document.createElement("div");
    applyPreferences("light", "reduce", root);
    expect(root.dataset.theme).toBe("light");
    expect(root.dataset.motion).toBe("reduce");

    applyPreferences("dark", "system", root);
    expect(root.dataset.theme).toBe("dark");
    expect(root.dataset.motion).toBeUndefined();
  });

  it("applies to the document root when no root is passed", () => {
    applyPreferences("light", "reduce");
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(document.documentElement.dataset.motion).toBe("reduce");

    applyPreferences("dark", "system");
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(document.documentElement.dataset.motion).toBeUndefined();
  });
});

describe("usePreferences", () => {
  it("loads stored values, persists changes and applies them to the root", () => {
    const storage = new FakeStorage();
    storage.setItem("dcc-theme", "light");
    storage.setItem("dcc-motion", "reduce");

    const { result } = renderHook(() => usePreferences(storage));
    expect(result.current.theme).toBe("light");
    expect(result.current.motion).toBe("reduce");
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(document.documentElement.dataset.motion).toBe("reduce");

    act(() => result.current.setTheme("dark"));
    expect(storage.getItem("dcc-theme")).toBe("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");

    act(() => result.current.setMotion("system"));
    expect(storage.getItem("dcc-motion")).toBe("system");
    expect(document.documentElement.dataset.motion).toBeUndefined();
  });

  it("works with no storage at all", () => {
    const { result } = renderHook(() => usePreferences(null));
    expect(result.current.theme).toBe("dark");
    expect(result.current.motion).toBe("system");
    expect(() => act(() => result.current.setTheme("light"))).not.toThrow();
    expect(document.documentElement.dataset.theme).toBe("light");
  });
});
