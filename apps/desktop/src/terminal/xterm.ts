// xterm construction. The only addon is @xterm/addon-fit (D90); no clipboard, links, images, serialize or attach.
// Terminal output is written into xterm only; the view never renders it as HTML.
import "@xterm/xterm/css/xterm.css";
import type { ITerminalOptions, Terminal } from "@xterm/xterm";
import type { FitAddon } from "@xterm/addon-fit";

/**
 * D90 options. `linkHandler.activate` is inert, so OSC 8 links neither navigate nor call `window.open`; the missing
 * clipboard addon keeps OSC 52 default-off; `onTitleChange` is deliberately not subscribed anywhere.
 */
export const TERMINAL_OPTIONS: ITerminalOptions = {
  allowProposedApi: false,
  scrollback: 5000,
  convertEol: false,
  cursorBlink: true,
  logLevel: "error",
  fontFamily: "JetBrains Mono Variable, Consolas, monospace",
  linkHandler: {
    activate: () => { /* inert by design: no navigation and no window opening */ },
    allowNonHttpProtocols: false,
  },
  windowsPty: { backend: "conpty" },
};

export interface TerminalHandle {
  term: Terminal;
  fit: FitAddon;
  dispose: () => void;
}

/** Load xterm and fit lazily so the rest of the desktop never pays for the renderer. */
export async function createTerminal(container: HTMLElement): Promise<TerminalHandle> {
  const [{ Terminal }, { FitAddon }] = await Promise.all([import("@xterm/xterm"), import("@xterm/addon-fit")]);
  const term = new Terminal(TERMINAL_OPTIONS);
  const fit = new FitAddon();
  term.loadAddon(fit);
  term.open(container);
  let disposed = false;
  return {
    term,
    fit,
    dispose: () => {
      if (disposed) return;
      disposed = true;
      try { term.dispose(); } catch { /* already disposed */ }
    },
  };
}
