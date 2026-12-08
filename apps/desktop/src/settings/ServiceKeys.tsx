// R22A/D123 (APPCTL, permanent): Settings → Service keys.
//
// One row per service NEXUS takes a key for, from `credential_services`. The key itself is typed into an
// uncontrolled password field and read only at submit: it is never put in component state, never rendered, never
// logged and never returned by the launcher (which stores it with DPAPI under the owner's account). Save clears the
// field immediately and reloads the list; Remove asks the launcher to delete the stored key. A launcher failure's
// own text is shown, bounded.
import { useCallback, useEffect, useRef, useState } from "react";
import type { JSX } from "react";
import type { Bridge } from "../api/bridge";
import type { CredentialService } from "../api/types";
import { Mono, Panel } from "../design/primitives";
import "./ServiceKeys.css";

/** Shown when the launcher cannot list the services (no promoted runtime, or the read failed). */
export const SERVICE_KEYS_UNAVAILABLE = "service keys not available";

const DETAIL_MAX = 300;

function errorText(err: unknown): string {
  const message = err instanceof Error ? err.message : String(err);
  return message.slice(0, DETAIL_MAX);
}

function savedText(service: CredentialService): string {
  if (!service.present) return "Not set";
  return service.set_utc ? `Saved ${service.set_utc}` : "Saved";
}

export function ServiceKeys({ bridge }: { bridge: Bridge }): JSX.Element {
  const [services, setServices] = useState<CredentialService[] | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  // Uncontrolled inputs: the key lives in the DOM field only until submit, never in React state.
  const inputs = useRef<Record<string, HTMLInputElement | null>>({});
  const mounted = useRef(true);

  const load = useCallback(async () => {
    try {
      const next = await bridge.credentialServices();
      if (!mounted.current) return;
      setServices(next);
      setLoaded(true);
    } catch (err) {
      if (!mounted.current) return;
      setServices(null);
      setLoaded(true);
      setError(errorText(err));
    }
  }, [bridge]);

  useEffect(() => {
    mounted.current = true;
    void load();
    return () => { mounted.current = false; };
  }, [load]);

  async function save(name: string) {
    const field = inputs.current[name];
    const secret = field?.value ?? "";
    // Clear the field before the call: the key is not left in the DOM while saving or afterwards.
    if (field) field.value = "";
    if (!secret) {
      setError("enter a key before saving");
      return;
    }
    setBusy(name);
    setError(null);
    try {
      const result = await bridge.setCredential(name, secret);
      if (!mounted.current) return;
      if (!result.stored) {
        setError("the launcher did not report the key as stored");
        return;
      }
      await load();
    } catch (err) {
      if (mounted.current) setError(errorText(err));
    } finally {
      if (mounted.current) setBusy(null);
    }
  }

  async function remove(name: string) {
    setBusy(name);
    setError(null);
    try {
      const result = await bridge.removeCredential(name);
      if (!mounted.current) return;
      if (!result.removed) setError("the launcher did not remove a stored key");
      await load();
    } catch (err) {
      if (mounted.current) setError(errorText(err));
    } finally {
      if (mounted.current) setBusy(null);
    }
  }

  if (!loaded) {
    return (
      <Panel title="Service keys">
        <p role="status" className="muted">loading service keys…</p>
      </Panel>
    );
  }

  if (services === null) {
    return (
      <Panel title="Service keys">
        <p role="status" className="muted">{SERVICE_KEYS_UNAVAILABLE}</p>
        {error && <p role="alert" className="warn">{error}</p>}
      </Panel>
    );
  }

  return (
    <Panel title="Service keys">
      <p className="set-group-note">
        Keys are encrypted by the native launcher under your Windows account. Once saved they are never shown again.
      </p>
      <table aria-label="Service keys">
        <thead>
          <tr>
            <th scope="col">Service</th>
            <th scope="col">Used for</th>
            <th scope="col">Status</th>
            <th scope="col">Key</th>
          </tr>
        </thead>
        <tbody>
          {services.map((service) => (
            <tr key={service.name}>
              <td>
                <div className="set-strong">{service.label}</div>
                <div className="muted">Create at <Mono>{service.url}</Mono></div>
                {service.env && <div className="muted">Env: <Mono>{service.env}</Mono></div>}
              </td>
              <td>{service.used_by}</td>
              <td className={service.present ? undefined : "muted"}>{savedText(service)}</td>
              <td>
                <div className="sk-key-cell">
                  <input
                    ref={(el) => { inputs.current[service.name] = el; }}
                    type="password"
                    autoComplete="off"
                    spellCheck={false}
                    aria-label={`${service.label} key`}
                    className="sk-key-input"
                  />
                  <button type="button" className="btn primary" disabled={busy !== null}
                          aria-label={`Save ${service.label}`} onClick={() => void save(service.name)}>
                    Save
                  </button>
                  <button type="button" className="btn ghost" disabled={busy !== null || !service.present}
                          aria-label={`Remove ${service.label}`} onClick={() => void remove(service.name)}>
                    Remove
                  </button>
                </div>
              </td>
            </tr>
          ))}
          {services.length === 0 && (
            <tr><td colSpan={4} className="muted">no services reported</td></tr>
          )}
        </tbody>
      </table>
      {error && <p role="alert" className="warn">{error}</p>}
    </Panel>
  );
}
