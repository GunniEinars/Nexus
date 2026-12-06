// Source-level guards for the integrated terminal (R4A): one addon only, no mobile import, no persistence, no HTML
// sink, no direct window opening. These complement the behavioural tests in TerminalView.test.tsx.
import { describe, expect, it } from "vitest";

const SOURCES = import.meta.glob("/src/**/*.{ts,tsx}", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const MOBILE_SOURCES = import.meta.glob("/src/mobile/**/*.{ts,tsx}", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const TERMINAL_SOURCES = import.meta.glob(["/src/terminal/**/*.{ts,tsx}", "!/src/terminal/**/*.test.*"],
  { query: "?raw", import: "default", eager: true }) as Record<string, string>;

function stripComments(text: string): string {
  return text.replace(/\/\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, "");
}

describe("terminal source rules", () => {
  it("imports no @xterm addon other than addon-fit anywhere under src", () => {
    const offenders: string[] = [];
    for (const [path, source] of Object.entries(SOURCES)) {
      for (const match of source.matchAll(/(?:from\s*|import\s*\(\s*)["'](@xterm\/addon-[^"']+)["']/g)) {
        if (match[1] !== "@xterm/addon-fit") offenders.push(`${path}: ${match[1]}`);
      }
    }
    expect(offenders).toEqual([]);
  });

  it("the mobile app never imports terminal code or xterm", () => {
    expect(Object.keys(MOBILE_SOURCES).length).toBeGreaterThan(0);
    for (const [path, source] of Object.entries(MOBILE_SOURCES)) {
      expect(source, path).not.toContain("@xterm/");
      expect(source, path).not.toMatch(/(?:from\s*|import\s*\(\s*)["'][^"']*\/terminal\//);
      expect(source, path).not.toMatch(/from\s+["'][^"']*\/App["']/);
    }
  });

  it("terminal code persists nothing and never writes HTML or opens a window", () => {
    expect(Object.keys(TERMINAL_SOURCES).length).toBeGreaterThan(0);
    for (const [path, source] of Object.entries(TERMINAL_SOURCES)) {
      const code = stripComments(source);
      expect(code, path).not.toMatch(/\b(localStorage|sessionStorage|indexedDB)\b/);
      expect(code, path).not.toContain("dangerouslySetInnerHTML");
      expect(code, path).not.toMatch(/window\.open\(/);
    }
  });
});
