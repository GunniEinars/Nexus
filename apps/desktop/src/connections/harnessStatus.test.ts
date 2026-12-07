import { describe, expect, it } from "vitest";
import {
  ANTIGRAVITY_SECURITY_PROFILE,
  CODEX_SECURITY_PROFILE,
  NO_SESSION,
  NOT_REPORTED,
  OWNER_LOGIN_PATH,
  formatResetTimes,
  summarizeHarness,
} from "./harnessStatus";

const LOCAL_STAMP = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/;

/** A host-profile tool entry; the API does not declare `status`/`qualified` yet, so the module takes `unknown`. */
function entry(over: Record<string, unknown> = {}): Record<string, unknown> {
  return { role: "harness", found: [], selected: null, ...over };
}

const FOUND = [{ path: "C:/tools/agy.exe", version: "1.5.25", auto_select: true }];
const SELECTED = "C:/tools/agy.exe";

const SIGNED_IN_STATUS = {
  state: "signed_in",
  auth_route: "personal_google_oauth",
  quota: [{
    pool: "Gemini Models",
    limit: "Weekly Limit Remaining",
    remaining_pct: 100.0,
    resets_utc: "2026-12-13T18:23:41Z",
  }],
  models: [{ id: "gemini-4-hydrogen-high", label: "Gemini 4 Hydrogen (High)" }],
  reasoning_profiles: ["high", "low", "medium", "xhigh"],
  billing: { authorized: "personal Google OAuth", enforced: ["useG1Credits:false per session"] },
};

describe("summarizeHarness: signed in", () => {
  const view = summarizeHarness("antigravity", entry({
    harness: "agy",
    found: FOUND,
    selected: SELECTED,
    qualified: true,
    status: SIGNED_IN_STATUS,
  }));

  it("reports the name, harness id, installation and version", () => {
    expect(view.key).toBe("antigravity");
    expect(view.name).toBe("Antigravity");
    expect(view.harnessId).toBe("agy");
    expect(view.installed).toBe(true);
    expect(view.selectedPath).toBe(SELECTED);
    expect(view.version).toBe("1.5.25");
  });

  it("reports auth state, route and billing", () => {
    expect(view.state).toBe("signed_in");
    expect(view.authRoute).toBe("personal_google_oauth");
    expect(view.billingAuthorized).toBe("personal Google OAuth");
    expect(view.billingEnforced).toEqual(["useG1Credits:false per session"]);
    expect(view.billingEnforcedReported).toBe(true);
  });

  it("reports each quota pool with local and UTC reset times", () => {
    expect(view.quota).toHaveLength(1);
    const pool = view.quota![0];
    expect(pool.pool).toBe("Gemini Models");
    expect(pool.limit).toBe("Weekly Limit Remaining");
    expect(pool.remainingPct).toBe(100);
    expect(pool.remainingText).toBe("100%");
    expect(pool.resetsUtc).toBe("2026-12-13T18:23:41Z");
    expect(pool.resetUtcText).toBe("2026-12-13 18:23");
    expect(pool.resetLocal).toMatch(LOCAL_STAMP);
  });

  it("reports models and reasoning profiles", () => {
    expect(view.models).toEqual([{ id: "gemini-4-hydrogen-high", label: "Gemini 4 Hydrogen (High)" }]);
    expect(view.reasoningProfiles).toEqual(["high", "low", "medium", "xhigh"]);
  });

  it("reports qualification and the fixed security-profile line, with no owner action", () => {
    expect(view.qualified).toBe(true);
    expect(view.qualificationText).toBe("qualified");
    expect(view.securityProfile).toBe(ANTIGRAVITY_SECURITY_PROFILE);
    expect(view.ownerActions).toEqual([]);
  });
});

describe("summarizeHarness: owner actions derived from state", () => {
  it("asks the owner to sign in when not signed in, and names the login document", () => {
    const view = summarizeHarness("codex", entry({
      found: [{ path: "C:/tools/codex.exe", version: "0.174.0", auto_select: true }],
      selected: "C:/tools/codex.exe",
      status: { state: "not_signed_in", auth_route: "none", quota: null, models: null, billing: {} },
    }));
    expect(view.installed).toBe(true);
    expect(view.state).toBe("not_signed_in");
    expect(view.ownerActions).toEqual([`sign in: see ${OWNER_LOGIN_PATH}`]);
  });

  it("reports a refused route with the route name", () => {
    const view = summarizeHarness("antigravity", entry({
      found: FOUND,
      selected: SELECTED,
      status: { state: "refused", auth_route: "api_key", quota: [], models: [], billing: {} },
    }));
    expect(view.ownerActions).toEqual(["route refused: api_key"]);
  });

  it("adds no owner action for an unknown state", () => {
    const view = summarizeHarness("antigravity", entry({
      found: FOUND,
      selected: SELECTED,
      status: { state: "unknown", auth_route: "none", quota: [], models: [], billing: {} },
    }));
    expect(view.state).toBe("unknown");
    expect(view.ownerActions).toEqual([]);
  });

  it("asks for an install (owner decision) when the harness is not found", () => {
    const view = summarizeHarness("antigravity", entry({ status: SIGNED_IN_STATUS }));
    expect(view.installed).toBe(false);
    expect(view.selectedPath).toBeNull();
    expect(view.version).toBe(NOT_REPORTED);
    expect(view.ownerActions).toEqual(["install (owner decision)"]);
  });

  it("treats a missing tool entry as not found, without guessing an auth state", () => {
    const view = summarizeHarness("codex", undefined);
    expect(view.installed).toBe(false);
    expect(view.harnessId).toBe("codex");
    expect(view.state).toBe(NOT_REPORTED);
    expect(view.ownerActions).toEqual(["install (owner decision)"]);
  });
});

describe("summarizeHarness: qualification", () => {
  it("marks a draft when qualified is false", () => {
    const view = summarizeHarness("antigravity", entry({ found: FOUND, selected: SELECTED, qualified: false }));
    expect(view.qualified).toBe(false);
    expect(view.qualificationText).toBe("draft, not yet qualified");
  });

  it("marks a draft when qualified is missing or the wrong type", () => {
    expect(summarizeHarness("antigravity", entry({})).qualificationText).toBe("draft, not yet qualified");
    expect(summarizeHarness("antigravity", entry({ qualified: "true" })).qualificationText)
      .toBe("draft, not yet qualified");
  });

  it("uses the fixed Codex security-profile line", () => {
    expect(summarizeHarness("codex", entry({})).securityProfile).toBe(CODEX_SECURITY_PROFILE);
  });
});

describe("summarizeHarness: missing session and wrong-typed data", () => {  it("says Codex has no session when quota or models are null", () => {
    const view = summarizeHarness("codex", entry({
      found: [{ path: "C:/tools/codex.exe", version: "0.174.0", auto_select: true }],
      selected: "C:/tools/codex.exe",
      status: { state: "not_signed_in", auth_route: "none", quota: null, models: null, billing: {} },
    }));
    expect(view.quota).toBeNull();
    expect(view.quotaText).toBe(NO_SESSION);
    expect(view.models).toBeNull();
    expect(view.modelsText).toBe(NO_SESSION);
  });

  it("does not claim no session for a non-Codex harness with null quota", () => {
    const view = summarizeHarness("antigravity", entry({
      status: { state: "signed_in", auth_route: "personal_google_oauth", quota: null, models: null, billing: {} },
    }));
    expect(view.quotaText).toBe(NOT_REPORTED);
    expect(view.modelsText).toBe(NOT_REPORTED);
  });

  it("reports every wrong-typed field as not reported", () => {
    const view = summarizeHarness("antigravity", {
      role: "harness",
      found: "not a list",
      selected: 42,
      harness: 7,
      qualified: "true",
      status: {
        state: 5,
        auth_route: ["personal_google_oauth"],
        quota: "not a list",
        models: { id: "gemini" },
        reasoning_profiles: 3,
        billing: { authorized: {}, enforced: "not a list" },
      },
    });

    expect(view.installed).toBe(false);
    expect(view.selectedPath).toBeNull();
    expect(view.version).toBe(NOT_REPORTED);
    expect(view.harnessId).toBe("antigravity");
    expect(view.state).toBe(NOT_REPORTED);
    expect(view.authRoute).toBe(NOT_REPORTED);
    expect(view.quota).toBeNull();
    expect(view.quotaText).toBe(NOT_REPORTED);
    expect(view.models).toBeNull();
    expect(view.modelsText).toBe(NOT_REPORTED);
    expect(view.reasoningProfiles).toBeNull();
    expect(view.reasoningText).toBe(NOT_REPORTED);
    expect(view.billingAuthorized).toBe(NOT_REPORTED);
    expect(view.billingEnforced).toEqual([]);
    expect(view.billingEnforcedReported).toBe(false);
    expect(view.qualificationText).toBe("draft, not yet qualified");
  });

  it("reports a per-candidate wrong type without inventing a version", () => {
    const view = summarizeHarness("antigravity", entry({
      found: [{ path: 5, version: "1.0.0" }, { path: "C:/tools/agy.exe", version: 42 }],
      selected: "C:/tools/agy.exe",
      status: { state: "signed_in", auth_route: "personal_google_oauth", quota: [], models: [], billing: {} },
    }));
    expect(view.installed).toBe(true);
    expect(view.version).toBe(NOT_REPORTED);
  });
});

describe("summarizeHarness: multiple quota pools and empty lists", () => {
  it("formats each pool's reset in both local time and UTC", () => {
    const view = summarizeHarness("antigravity", entry({
      found: FOUND,
      selected: SELECTED,
      status: {
        state: "signed_in",
        auth_route: "personal_google_oauth",
        quota: [
          { pool: "Gemini Models", limit: "Daily", remaining_pct: 42.5, resets_utc: "2026-12-07T01:05:00Z" },
          { pool: "Gemini Flash", limit: "Weekly", remaining_pct: 0, resets_utc: "2026-12-14T09:30:00Z" },
        ],
        models: [],
        billing: {},
      },
    }));

    expect(view.quota).toHaveLength(2);
    const [daily, weekly] = view.quota!;
    expect(daily.pool).toBe("Gemini Models");
    expect(daily.remainingText).toBe("42.5%");
    expect(daily.resetUtcText).toBe("2026-12-07 01:05");
    expect(daily.resetLocal).toMatch(LOCAL_STAMP);
    expect(weekly.pool).toBe("Gemini Flash");
    expect(weekly.remainingText).toBe("0%");
    expect(weekly.resetUtcText).toBe("2026-12-14 09:30");
    expect(weekly.resetLocal).toMatch(LOCAL_STAMP);
  });

  it("shows an empty reported list as none reported, never a guess", () => {
    const view = summarizeHarness("antigravity", entry({
      status: { state: "signed_in", auth_route: "personal_google_oauth", quota: [], models: [], billing: {} },
    }));
    expect(view.quota).toEqual([]);
    expect(view.quotaText).toBe("none reported");
    expect(view.models).toEqual([]);
    expect(view.modelsText).toBe("none reported");
  });

  it("leaves an unparseable reset time as not reported", () => {
    const times = formatResetTimes("not-a-date");
    expect(times).toBeNull();
    const view = summarizeHarness("antigravity", entry({
      status: { state: "signed_in", auth_route: "personal_google_oauth", billing: {},
                quota: [{ pool: "P", limit: "L", remaining_pct: 1, resets_utc: "not-a-date" }], models: [] },
    }));
    const pool = view.quota![0];
    expect(pool.resetsUtc).toBeNull();
    expect(pool.resetLocal).toBe(NOT_REPORTED);
    expect(pool.resetUtcText).toBe(NOT_REPORTED);
  });
});

// R11C/D97: the seven harness status levels, reported separately and never collapsed into one "ready".
const SEVEN_LEVELS = [
  { key: "installed", label: "Installed", state: "yes", detail: "installed, version 0.174.0" },
  { key: "authenticated", label: "Authenticated", state: "yes", detail: "auth route chatgpt" },
  { key: "entitlement_verified", label: "Entitlement verified", state: "unverified",
    detail: "entitlement verified only as the route; quota not verified" },
  { key: "execution_compatible", label: "Execution compatible", state: "blocked",
    detail: "Codex sandbox backend disabled on this host" },
  { key: "security_profile_compatible", label: "Security-profile compatible", state: "no",
    detail: "security profile mode0 is not in the qualified profiles" },
  { key: "operationally_qualified", label: "Operationally qualified", state: "no",
    detail: "not operationally qualified: prerequisite not yes: execution_compatible" },
  { key: "host_blocked", label: "Blocked by host limitation", state: "yes",
    detail: "Codex sandbox backend disabled on this host" },
];

describe("summarizeHarness: status levels (R11C/D97)", () => {
  it("keeps all seven levels in order, with their state and detail", () => {
    const view = summarizeHarness("codex", entry({
      status: { state: "not_signed_in", auth_route: "none", levels: SEVEN_LEVELS },
    }));
    expect(view.levels).toEqual(SEVEN_LEVELS);
  });

  it("accepts the levels on the entry itself too", () => {
    const view = summarizeHarness("codex", entry({ levels: SEVEN_LEVELS }));
    expect(view.levels).toEqual(SEVEN_LEVELS);
  });

  it("reports no levels when the field is absent, so the card renders as before", () => {
    expect(summarizeHarness("codex", entry({ status: { state: "not_signed_in", auth_route: "none" } })).levels)
      .toBeNull();
    expect(summarizeHarness("codex", undefined).levels).toBeNull();
  });

  it("treats a wrong-typed payload as no levels and never invents one", () => {
    expect(summarizeHarness("codex", entry({
      status: { state: "not_signed_in", auth_route: "none", levels: "not a list" },
    })).levels).toBeNull();
    const view = summarizeHarness("codex", entry({ levels: [
      { key: 5, state: "yes" },
      { key: "installed", label: "Installed", state: "something", detail: "x" },
    ] }));
    expect(view.levels).toEqual([
      { key: "installed", label: "Installed", state: "unverified", detail: "x" },
    ]);
  });
});
