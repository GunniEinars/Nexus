// Per-viewer appearance preferences (theme, motion) and the hook the shell uses to own them.
//
// Storage is optional and may be unavailable (privacy settings, an embedded webview, a test). Every read and
// write is guarded: a missing, blocked or throwing Storage must never break rendering. The defaults are the
// current behaviour: dark theme, follow the OS reduced-motion preference.
import { useCallback, useEffect, useState } from "react";

export type Theme = "dark" | "light";
export type MotionPref = "system" | "reduce";

/** A keyboard shortcut the shell advertises. The App owns the list; views only render it. */
export interface Shortcut {
  keys: string[];
  action: string;
}

export const THEME_KEY = "dcc-theme";
export const MOTION_KEY = "dcc-motion";
export const API_AUTOSTART_KEY = "dcc-api-autostart";

/** The browser's localStorage, or null when it cannot be reached. Never throws. */
function defaultStorage(): Storage | null {
  try {
    return typeof window !== "undefined" ? window.localStorage : null;
  } catch {
    return null;
  }
}

/** `undefined` means "use the browser's storage"; an explicit null means "there is none". */
function resolveStorage(storage?: Storage | null): Storage | null {
  return storage === undefined ? defaultStorage() : storage;
}

export function loadTheme(storage?: Storage | null): Theme {
  try {
    return resolveStorage(storage)?.getItem(THEME_KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

export function saveTheme(t: Theme, storage?: Storage | null): void {
  try {
    resolveStorage(storage)?.setItem(THEME_KEY, t);
  } catch {
    /* a preference is per-viewer convenience; failing to persist it is not an error */
  }
}

export function loadMotion(storage?: Storage | null): MotionPref {
  try {
    return resolveStorage(storage)?.getItem(MOTION_KEY) === "reduce" ? "reduce" : "system";
  } catch {
    return "system";
  }
}

export function saveMotion(m: MotionPref, storage?: Storage | null): void {
  try {
    resolveStorage(storage)?.setItem(MOTION_KEY, m);
  } catch {
    /* see saveTheme */
  }
}

/**
 * Whether the app may start the local API once by itself when it is unreachable at launch. The default is on:
 * only an explicit stored `"off"` disables it, so a missing, unreadable or unavailable storage still starts the
 * API (the finished app never needs a terminal — SECDEC §7).
 */
export function loadApiAutostart(storage?: Storage | null): boolean {
  try {
    return resolveStorage(storage)?.getItem(API_AUTOSTART_KEY) !== "off";
  } catch {
    return true;
  }
}

export function saveApiAutostart(on: boolean, storage?: Storage | null): void {
  try {
    resolveStorage(storage)?.setItem(API_AUTOSTART_KEY, on ? "on" : "off");
  } catch {
    /* see saveTheme */
  }
}

/**
 * Mirror the preferences onto the document root: `data-theme` always, and `data-motion="reduce"` only when the
 * owner asked for reduced motion. "system" removes the attribute so tokens.css and motion.css leave the OS
 * `prefers-reduced-motion` preference in charge.
 */
export function applyPreferences(
  theme: Theme,
  motion: MotionPref,
  root: HTMLElement = document.documentElement,
): void {
  root.dataset.theme = theme;
  if (motion === "reduce") root.dataset.motion = "reduce";
  else delete root.dataset.motion;
}

export interface Preferences {
  theme: Theme;
  motion: MotionPref;
  setTheme: (t: Theme) => void;
  setMotion: (m: MotionPref) => void;
}

/**
 * Own the two preferences: load once, persist on change, and apply the resulting data attributes to the root.
 * The storage is resolved once so a caller may pass a fake in tests or null when storage is unavailable.
 */
export function usePreferences(storage?: Storage | null): Preferences {
  const [resolved] = useState<Storage | null>(() => resolveStorage(storage));
  const [theme, setThemeValue] = useState<Theme>(() => loadTheme(resolved));
  const [motion, setMotionValue] = useState<MotionPref>(() => loadMotion(resolved));

  useEffect(() => {
    applyPreferences(theme, motion);
  }, [theme, motion]);

  const setTheme = useCallback((t: Theme) => {
    setThemeValue(t);
    saveTheme(t, resolved);
  }, [resolved]);

  const setMotion = useCallback((m: MotionPref) => {
    setMotionValue(m);
    saveMotion(m, resolved);
  }, [resolved]);

  return { theme, motion, setTheme, setMotion };
}
