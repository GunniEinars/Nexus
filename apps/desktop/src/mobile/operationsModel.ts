// R20B (SETUI): mobile display helpers for the Operations runtime-settings screen.
//
// The setting registry itself comes from `GET /r/v1/projects/{id}/settings` (`runtime_settings.effective`, D117); this
// module only decides how the phone presents it and whether the paired device may change it.
//
// Tiers mirror `gateway.py`: a paired device is admitted at the emergency and standard tiers, while restricted
// commands (including `set_runtime_settings`, D117) are refused remotely until passkey step-up exists (D52). The
// phone's tier is therefore `standard` today, lower than the command's `restricted` requirement. The screen shows the
// requirement and every registry entry instead of hiding what it cannot change.
import type { RuntimeSettingEntry, RuntimeSettingsInfo } from "../api/types";

export type GatewayTier = "emergency" | "standard" | "restricted";

const TIER_RANK: Record<GatewayTier, number> = { emergency: 0, standard: 1, restricted: 2 };

/** `set_runtime_settings` is in the gateway's restricted tier (`gateway.TIERS`, D117). */
export const RUNTIME_SETTINGS_TIER: GatewayTier = "restricted";

/**
 * A paired phone is admitted at the emergency and standard tiers only: the gateway refuses every restricted command
 * remotely (`gateway.py` `_route`), so this is the tier the screen compares with. A caller may override it when a
 * future gateway reports or grants something else.
 */
export const PAIRED_DEVICE_TIER: GatewayTier = "standard";

/** True when `deviceTier` is at least `requiredTier`. */
export function tierAllows(deviceTier: GatewayTier, requiredTier: GatewayTier): boolean {
  return TIER_RANK[deviceTier] >= TIER_RANK[requiredTier];
}

/** The owner-facing explanation shown when the paired device's tier is below the command's requirement. */
export function tierRequirementText(deviceTier: GatewayTier): string {
  return `Runtime settings are in the gateway's ${RUNTIME_SETTINGS_TIER} tier. This paired device is at the `
    + `${deviceTier} tier, so they are read-only here. Change them on the desktop or with the owner CLI.`;
}

/**
 * The groups to render: the API's display order first, then any group that has entries but was not listed, so no
 * setting is hidden by an incomplete report.
 */
export function settingGroups(info: RuntimeSettingsInfo): string[] {
  const groups = [...info.groups];
  for (const entry of info.settings) {
    if (!groups.includes(entry.group)) groups.push(entry.group);
  }
  return groups;
}

/** The entries of one group, in registry order. */
export function entriesInGroup(info: RuntimeSettingsInfo, group: string): RuntimeSettingEntry[] {
  return info.settings.filter((entry) => entry.group === group);
}

/** A readable heading from a registry group id (`recovery` -> `Recovery`); unknown groups stay recognisable. */
export function groupLabel(group: string): string {
  if (group.trim() === "") return "Other";
  return group.charAt(0).toUpperCase() + group.slice(1);
}
