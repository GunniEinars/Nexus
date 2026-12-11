// N23 (audit 4.1): "Will this actually run?" before a mission is sent. This is the pure part: given the facts the
// app can already read, it lists every reason the principal would not act on a mission, in plain words, each with
// the fix the owner can take. It never mentions ids, state names or decision numbers.

export interface ReadinessBlocker {
  /** What stops the mission from running, in plain words. */
  reason: string;
  /** What the owner can do about it. */
  fix: string;
}

export interface ReadinessFacts {
  /** `snapshot.configured.auto_architect`; null means unknown (an older NEXUS), and only an explicit false blocks. */
  autoPrincipal: boolean | null;
  /** `activations.paused`: automatic activation is paused for this project. */
  activationPaused: boolean;
  /** `activations.remaining`: activations left today; null means the report is unavailable (older NEXUS). */
  activationsRemaining: number | null;
  /** `autonomy.paused`: the owner paused all autonomy everywhere. */
  autonomyPaused: boolean;
  /** `snapshot.supervisor.running`. */
  supervisorRunning: boolean;
  /** `snapshot.supervisor.paused`: this project is paused. */
  projectPaused: boolean;
  /** An active `claude-limit-` alert in `alerts`. */
  claudeLimitAlert: boolean;
  /** `snapshot.auth_hold`: the reason principal activations are halted, or null. */
  authHold: string | null;
}

export interface Readiness {
  ready: boolean;
  blockers: ReadinessBlocker[];
}

/** Every blocker in the order the owner should think about it; no facts available means no guessed blocker. */
export function readiness(facts: ReadinessFacts): Readiness {
  const blockers: ReadinessBlocker[] = [];

  if (facts.autoPrincipal === false) {
    blockers.push({
      reason: "The automatic principal is off for this project.",
      fix: "Turn on automatic activation in Settings → Runtime.",
    });
  }
  if (facts.activationPaused) {
    blockers.push({
      reason: "Automatic activation is paused for this project.",
      fix: "Resume it in Settings → Principal activity.",
    });
  }
  if (facts.activationsRemaining !== null && facts.activationsRemaining <= 0) {
    blockers.push({
      reason: "Today's allowance of automatic activations is used up.",
      fix: "Wait for the daily reset, or raise today's allowance in Settings → Principal activity.",
    });
  }
  if (facts.autonomyPaused) {
    blockers.push({
      reason: "All autonomy is paused.",
      fix: "Resume autonomy from the banner on screen or the command palette.",
    });
  }
  if (!facts.supervisorRunning) {
    blockers.push({
      reason: "The supervisor is not running.",
      fix: "Start the supervisor.",
    });
  }
  if (facts.projectPaused) {
    blockers.push({
      reason: "This project is paused.",
      fix: "Resume this project.",
    });
  }
  if (facts.claudeLimitAlert) {
    blockers.push({
      reason: "A Claude usage limit alert is active.",
      fix: "Wait for the limit to reset, or switch to another Claude account.",
    });
  }
  if (facts.authHold !== null && facts.authHold !== "") {
    blockers.push({
      reason: "An authentication hold is stopping principal activations.",
      fix: "Sign in to Claude again to clear the hold.",
    });
  }

  return { ready: blockers.length === 0, blockers };
}
