import { describe, expect, it } from "vitest";
import { SECTIONS, SHORTCUTS } from "../App";
import { sectionShortcutKeys, sectionShortcutLabel } from "./shortcuts";

describe("section shortcuts (D63, owner-decisions #8)", () => {
  it("gives Alt+1..9 to the first nine sections and Ctrl+, to Settings", () => {
    expect(sectionShortcutLabel("mission", 0)).toBe("Alt+1");
    expect(sectionShortcutLabel("x", 8)).toBe("Alt+9");
    expect(sectionShortcutKeys("x", 9)).toBeNull();
    expect(sectionShortcutLabel("settings", 11)).toBe("Ctrl+,");
  });

  it("never advertises a shortcut that does not work (no Alt+10 or higher)", () => {
    const alt = SHORTCUTS.filter((s) => s.keys[0] === "Alt").map((s) => Number(s.keys[1]));
    expect(alt.every((n) => n >= 1 && n <= 9)).toBe(true);
    expect(SHORTCUTS.some((s) => s.keys.join("+") === "Ctrl+," && s.action === "Open Settings")).toBe(true);
    expect(SECTIONS.length).toBeGreaterThan(9);   // the situation that made this necessary
  });
});
