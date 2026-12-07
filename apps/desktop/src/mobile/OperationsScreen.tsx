// R20B/D117 (SETUI): mobile Operations settings.
//
// Every entry of the owner-adjustable runtime settings registry is rendered from `GET /r/v1/projects/{id}/settings`.
// Nothing is hard-coded: labels, types, groups, bounds, effective values and defaults all come from the API, and the
// desktop Operations panel reads the same report.
//
// `set_runtime_settings` is in the gateway's restricted tier. A paired phone is admitted at standard/emergency only,
// so the screen is read-only here and says which tier the change needs. The requirement is shown, never silently
// hidden: all settings remain visible, including the ones the phone cannot change. A caller may pass a higher
// `deviceTier` (a future gateway with step-up); the requirement note then disappears. This build does not attempt a
// restricted command, because the gateway would refuse it.
import { useEffect, useState } from "react";
import type { RuntimeSettingsInfo } from "../api/types";
import { formatValue } from "../settings/runtimeSettingsModel";
import {
  EmptyState, ErrorNotice, Loading, MobileSurface, ScreenHeader,
  isHttpStatus, projectPath, type MobileClientLike,
} from "./shared";
import {
  PAIRED_DEVICE_TIER, RUNTIME_SETTINGS_TIER, entriesInGroup, groupLabel, settingGroups,
  tierAllows, tierRequirementText, type GatewayTier,
} from "./operationsModel";

/** Shown when the gateway has no `/r/v1/projects/{id}/settings` route yet (or does not know the project). */
export const OPERATIONS_UNAVAILABLE = "Runtime settings are not available from this workstation yet.";

export function OperationsScreen({ client, projectId, deviceTier = PAIRED_DEVICE_TIER, onBack, onPairAgain }: {
  client: MobileClientLike;
  projectId: string;
  /** The paired device's gateway tier. Defaults to the phone pairing's ceiling (standard). */
  deviceTier?: GatewayTier;
  onBack?: () => void;
  onPairAgain?: () => void;
}) {
  const [info, setInfo] = useState<RuntimeSettingsInfo | null>(null);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let alive = true;
    setInfo(null);
    setLoadError(null);
    client
      .get<RuntimeSettingsInfo>(projectPath(projectId, "/settings"))
      .then((next) => { if (alive) setInfo(next); })
      .catch((error) => { if (alive) setLoadError(error); });
    return () => { alive = false; };
  }, [client, projectId, reload]);

  const tierLower = !tierAllows(deviceTier, RUNTIME_SETTINGS_TIER);
  const groups = info === null ? [] : settingGroups(info);

  return (
    <MobileSurface>
      <ScreenHeader title="Operations" subtitle="Runtime settings" onBack={onBack} />

      <div className="mt-main is-notabbed">
        {loadError != null ? (
          isHttpStatus(loadError, 404) ? (
            <EmptyState title={OPERATIONS_UNAVAILABLE} detail="Update the workstation gateway to enable this screen." />
          ) : (
            <ErrorNotice error={loadError} onRetry={() => setReload((n) => n + 1)} onPairAgain={onPairAgain} />
          )
        ) : info === null ? (
          <Loading label="Loading runtime settings…" />
        ) : (
          <>
            {tierLower && (
              <p className="mt-warning" role="status">{tierRequirementText(deviceTier)}</p>
            )}

            <p className="mt-note">
              These values come from the runtime settings registry. They apply on the supervisor's next tick, without
              a restart.
            </p>

            {groups.map((group) => {
              const entries = entriesInGroup(info, group);
              if (entries.length === 0) return null;
              return (
                <section key={group} className="mt-card" aria-label={groupLabel(group)}>
                  <div className="mt-card-head">
                    <h2 className="mt-card-title">{groupLabel(group)}</h2>
                    <span className="mt-card-sub">{entries.length}</span>
                  </div>
                  <ul className="mt-rows">
                    {entries.map((entry) => (
                      <li key={entry.key} className="mt-row" data-setting={entry.key} data-setting-type={entry.type}>
                        <span className="mt-row-main">
                          <span className="mt-row-title">{entry.label}</span>
                          <span className="mt-row-sub">
                            <span className="mt-mono">{entry.key}</span> · default {formatValue(entry.default)}
                          </span>
                          <span className="mt-row-sub">
                            Effective: <b className="mt-mono">{formatValue(entry.value)}</b>
                          </span>
                        </span>
                      </li>
                    ))}
                  </ul>
                </section>
              );
            })}
          </>
        )}
      </div>
    </MobileSurface>
  );
}
