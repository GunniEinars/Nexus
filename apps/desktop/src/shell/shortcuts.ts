// Section shortcuts (D63, owner-decisions #8): Alt+1…9 for the first nine sections; Settings is Ctrl+, wherever it
// sits; any other section beyond the ninth has no shortcut (reachable from the sidebar and the command palette).
// One source for the key handler, the shortcut list, the palette hints and the sidebar tooltips, so they never
// advertise a shortcut that does not work.

/** The keys of a section's shortcut, or null when it has none. */
export function sectionShortcutKeys(id: string, index: number): string[] | null {
  if (id === "settings") return ["Ctrl", ","];
  return index < 9 ? ["Alt", String(index + 1)] : null;
}

/** Human-readable form ("Alt+3", "Ctrl+,") or null. */
export function sectionShortcutLabel(id: string, index: number): string | null {
  const keys = sectionShortcutKeys(id, index);
  return keys ? keys.join("+") : null;
}
