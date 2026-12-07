// R20A/D113 (BILLMODES): pure helpers for the Connections → Usage policy panel.
//
// The policy report comes from `GET /v1/providers`; the editable entry mirrors what `provider_policy.validate` accepts.
// There is deliberately no field for keys, tokens or credentials: those stay in `dcc credentials`.
import type {
  ProviderBudgets,
  ProviderMechanism,
  ProviderMode,
  ProviderPolicyEntry,
  ProviderPolicyRow,
} from "../api/types";

/** Modes that authorize paid inference and therefore need the explicit confirmation dialog. */
export function isPaidMode(mode: string): boolean {
  return mode === "paid_uncapped" || mode === "paid_capped";
}

/** A provider with no policy entry keeps its existing behaviour. */
export function isLegacyRow(row: ProviderPolicyRow): boolean {
  return row.mode === "legacy" || row.configured_mode === null;
}

export const LEGACY_TEXT = "legacy — existing behaviour";

/** The `free_allowance_confirmed` acknowledgement is required only for free_only on pay_as_you_go. */
export function freeAllowanceNeeded(mode: string, mechanism: string): boolean {
  return mode === "free_only" && mechanism === "pay_as_you_go";
}

export const MODE_LABEL: Record<string, string> = {
  disabled: "disabled",
  free_only: "free only",
  paid_uncapped: "paid, uncapped",
  paid_capped: "paid, capped",
  legacy: "legacy",
};

export const MECHANISM_LABEL: Record<string, string> = {
  free_tier: "free tier",
  prepaid: "prepaid",
  pay_as_you_go: "pay as you go",
  subscription: "subscription",
  local: "local",
};

const BUDGET_ORDER: (keyof ProviderBudgets)[] = ["per_task", "daily", "monthly"];

/** Display text for the configured budgets; an empty budget map means no NEXUS cap. */
export function formatBudgets(budgets: ProviderBudgets | undefined): string {
  if (!budgets) return "none";
  const parts = BUDGET_ORDER
    .filter((key) => typeof budgets[key] === "number")
    .map((key) => `${key.replace("_", " ")} ${budgets[key]}`);
  return parts.length > 0 ? parts.join(" · ") : "none";
}

export interface PolicyDraft {
  mode: ProviderMode;
  mechanism: ProviderMechanism;
  budgets: Record<keyof ProviderBudgets, string>;
  freeConfirmed: boolean;
  reason: string;
}

/** Editor state for one provider row; a legacy row starts from `disabled` so an explicit choice is required. */
export function draftFromRow(row: ProviderPolicyRow, mechanisms: ProviderMechanism[]): PolicyDraft {
  const mode: ProviderMode = row.mode === "legacy" ? "disabled" : row.mode;
  const budgets = row.budgets ?? {};
  return {
    mode,
    mechanism: row.mechanism ?? mechanisms[0] ?? "prepaid",
    budgets: {
      per_task: typeof budgets.per_task === "number" ? String(budgets.per_task) : "",
      daily: typeof budgets.daily === "number" ? String(budgets.daily) : "",
      monthly: typeof budgets.monthly === "number" ? String(budgets.monthly) : "",
    },
    freeConfirmed: false,
    reason: "",
  };
}

export interface BuiltEntry {
  entry?: ProviderPolicyEntry;
  error?: string;
}

/**
 * Build the `entry` the command carries. Budgets are included only for `paid_capped`; the free-allowance
 * acknowledgement only for `free_only` on `pay_as_you_go`. A malformed budget or a missing acknowledgement is
 * refused locally; the server validates the same rules again.
 */
export function buildEntry(draft: PolicyDraft): BuiltEntry {
  if (draft.mode === "legacy") return { error: "Choose a usage mode (legacy is not a mode you can set)." };
  const entry: ProviderPolicyEntry = { mode: draft.mode, mechanism: draft.mechanism };
  if (draft.mode === "paid_capped") {
    const budgets: ProviderBudgets = {};
    for (const key of BUDGET_ORDER) {
      const text = draft.budgets[key].trim();
      if (text === "") continue;
      if (!/^[+]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(text)) {
        return { error: `The ${key.replace("_", " ")} budget must be a positive number.` };
      }
      const value = Number(text);
      if (!Number.isFinite(value) || value <= 0) {
        return { error: `The ${key.replace("_", " ")} budget must be a positive number.` };
      }
      budgets[key] = value;
    }
    if (Object.keys(budgets).length > 0) entry.budgets = budgets;
  }
  if (freeAllowanceNeeded(draft.mode, draft.mechanism)) {
    if (!draft.freeConfirmed) {
      return { error: "Confirm the free allowance on the pay-as-you-go account before saving." };
    }
    entry.free_allowance_confirmed = true;
  }
  return { entry };
}
