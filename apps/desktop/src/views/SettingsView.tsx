// Settings view (R5 S4): appearance preferences, configured models, the owner's shortcut list.
//
// Everything here is either a local preference or a value the API explicitly labels as configuration. Model
// strings are shown as plain text and marked "configured" because no observed model evidence exists on this
// screen (DECISIONS D29). The advisor is not available: consultation needs the owner's authorization (D14).
// The shortcut list belongs to the App shell and arrives as a prop; this view never invents shortcuts.
import type { JSX } from "react";
import type { Snapshot } from "../api/types";
import { Empty, Kbd, Mono, Panel, Unknown } from "../design/primitives";
import type { MotionPref, Shortcut, Theme } from "../shell/preferences";
import "../shell/motion.css";

/** Layout only; every size comes from a token. */
const COLUMN = { display: "flex", flexDirection: "column", gap: "var(--s-4)" } as const;
const ROW = { display: "flex", flexWrap: "wrap", gap: "var(--s-4)" } as const;
const OPTION = { display: "inline-flex", alignItems: "center", gap: "var(--s-1)" } as const;
/** Remove the UA fieldset chrome; grouping and labels are native, the panel supplies the visual surface. */
const FIELDSET = { border: "none", margin: 0, padding: 0 } as const;

function ConfiguredModels({ snapshot }: { snapshot: Snapshot | null }): JSX.Element {
  const worker = snapshot?.configured.worker_model ?? null;
  const principal = snapshot?.configured.architect_model ?? null;
  return (
    <>
      <dl className="kv">
        <dt>Worker model</dt>
        <dd>
          {worker ? <Mono>{worker}</Mono> : <Unknown what="worker model" />}
          {" "}<span className="muted">configured</span>
        </dd>
        <dt>Principal model</dt>
        <dd>
          {principal ? <Mono>{principal}</Mono> : <Unknown what="principal model" />}
          {" "}<span className="muted">configured</span>
        </dd>
      </dl>
      <p className="muted">
        {snapshot
          ? "These are configured values, not observed model evidence (D29)."
          : "No snapshot received: the configured models are unknown, and no model is claimed."}
      </p>
    </>
  );
}

export function SettingsView({
  theme,
  onTheme,
  motion,
  onMotion,
  snapshot,
  shortcuts,
}: {
  theme: Theme;
  onTheme: (t: Theme) => void;
  motion: MotionPref;
  onMotion: (m: MotionPref) => void;
  snapshot: Snapshot | null;
  shortcuts: Shortcut[];
}): JSX.Element {
  return (
    <div className="pad" style={COLUMN}>
      <Panel title="Appearance">
        <div style={COLUMN}>
          <fieldset style={FIELDSET}>
            <legend>Theme</legend>
            <div style={ROW}>
              <label style={OPTION}>
                <input
                  type="radio"
                  name="dcc-theme"
                  value="dark"
                  checked={theme === "dark"}
                  onChange={() => onTheme("dark")}
                />
                Dark
              </label>
              <label style={OPTION}>
                <input
                  type="radio"
                  name="dcc-theme"
                  value="light"
                  checked={theme === "light"}
                  onChange={() => onTheme("light")}
                />
                Light
              </label>
            </div>
          </fieldset>
          <fieldset style={FIELDSET}>
            <legend>Motion</legend>
            <div style={ROW}>
              <label style={OPTION}>
                <input
                  type="radio"
                  name="dcc-motion"
                  value="system"
                  checked={motion === "system"}
                  onChange={() => onMotion("system")}
                />
                Follow system
              </label>
              <label style={OPTION}>
                <input
                  type="radio"
                  name="dcc-motion"
                  value="reduce"
                  checked={motion === "reduce"}
                  onChange={() => onMotion("reduce")}
                />
                Reduce motion
              </label>
            </div>
            <p className="muted">
              Follow system leaves the OS reduced-motion preference in charge. Reduce motion stops the
              duration tokens and disables the live-event highlight.
            </p>
          </fieldset>
        </div>
      </Panel>

      <Panel title="Models">
        <ConfiguredModels snapshot={snapshot} />
      </Panel>

      <Panel title="Advisor">
        <p>
          <span className="muted">Status:</span>{" "}
          <span>off — consultation not authorized by the owner (D14)</span>
        </p>
        <p className="muted">
          An advisor consultation could only be displayed from an observed event, and none is authorized.
        </p>
      </Panel>

      <Panel title="Keyboard shortcuts">
        {shortcuts.length === 0 ? (
          <Empty title="No shortcuts registered" detail="The application shell supplies the shortcut list." />
        ) : (
          <table>
            <thead>
              <tr>
                <th scope="col">Shortcut</th>
                <th scope="col">Action</th>
              </tr>
            </thead>
            <tbody>
              {shortcuts.map((s, i) => (
                <tr key={`${s.action}-${i}`}>
                  <td>
                    {s.keys.map((key, j) => (
                      <span key={`${key}-${j}`}>
                        {j > 0 ? " + " : null}
                        <Kbd>{key}</Kbd>
                      </span>
                    ))}
                  </td>
                  <td>{s.action}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>
    </div>
  );
}
