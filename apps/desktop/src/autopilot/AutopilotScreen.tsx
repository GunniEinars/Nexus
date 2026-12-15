// AP2 (plan APP_VISION_GAP §7.1): the Autopilot screen. The owner describes the mission, chooses when the run
// should stop, checks the six-item preflight and starts the run after confirming. Everything here is plain words
// for the owner: the screen only talks to `bridge.autopilotPreflight` and hands the chosen plan to `onStart`.
import { useRef, useState } from "react";
import type { JSX } from "react";
import type { AutopilotPreflight, Bridge, PreflightItem, RunUntil } from "../api/bridge";
import "./AutopilotScreen.css";

/** Shown when the API has no preflight route (an older NEXUS). */
export const AUTOPILOT_PREFLIGHT_UNAVAILABLE = "This NEXUS cannot check before starting yet.";

export interface AutopilotPlan {
  mission: string;
  runUntil: RunUntil;
  hours?: number;
  budgetUsd?: number;
  maxActivations?: number;
}

const RUN_UNTIL_OPTIONS: { value: RunUntil; label: string }[] = [
  { value: "back", label: "I'm back" },
  { value: "hours", label: "A number of hours" },
  { value: "budget", label: "The budget is spent" },
  { value: "done", label: "The goal is done" },
];

const ITEM_MARKER: Record<PreflightItem["state"], string> = {
  ok: "✓",
  warn: "!",
  fail: "✕",
};

const ITEM_STATE_CLASS: Record<PreflightItem["state"], string> = {
  ok: "autopilot-item-ok",
  warn: "autopilot-item-warn",
  fail: "autopilot-item-fail",
};

const ITEM_STATE_LABEL: Record<PreflightItem["state"], string> = {
  ok: "OK",
  warn: "Warning",
  fail: "Problem",
};

export const DEFAULT_HOURS = 8;
export const MIN_HOURS = 1;
export const MAX_HOURS = 24;
export const DEFAULT_BUDGET_USD = 2;
export const MIN_BUDGET_USD = 0.5;
export const MAX_BUDGET_USD = 15;
export const BUDGET_STEP_USD = 0.5;
export const DEFAULT_MAX_ACTIVATIONS = 20;
export const MIN_ACTIVATIONS = 1;
export const MAX_ACTIVATIONS = 100;

/** The chosen "Run until" in words for the confirmation question. */
function choicePhrase(runUntil: RunUntil, hours: number, budgetUsd: number, maxActivations: number): string {
  switch (runUntil) {
    case "back":
      return "I'm back";
    case "hours":
      return `${hours} hours`;
    case "budget":
      return `$${budgetUsd.toFixed(2)} of DeepSeek or ${maxActivations} principal wake-ups are used`;
    case "done":
      return "the goal is done";
  }
}

function parseHours(text: string): number | null {
  const trimmed = text.trim();
  if (!/^\d+$/.test(trimmed)) return null;
  const value = Number(trimmed);
  return value >= MIN_HOURS && value <= MAX_HOURS ? value : null;
}

function parseBudget(text: string): number | null {
  const trimmed = text.trim();
  if (!/^\d+(\.\d+)?$/.test(trimmed)) return null;
  const value = Number(trimmed);
  return Number.isFinite(value) && value >= MIN_BUDGET_USD && value <= MAX_BUDGET_USD ? value : null;
}

function parseActivations(text: string): number | null {
  const trimmed = text.trim();
  if (!/^\d+$/.test(trimmed)) return null;
  const value = Number(trimmed);
  return value >= MIN_ACTIVATIONS && value <= MAX_ACTIVATIONS ? value : null;
}

export function AutopilotScreen({ bridge, projectId, onStart }: {
  bridge: Bridge;
  projectId: string;
  onStart: (plan: AutopilotPlan) => Promise<void>;
}): JSX.Element {
  const [mission, setMission] = useState("");
  const [runUntil, setRunUntil] = useState<RunUntil>("back");
  const [hoursText, setHoursText] = useState(String(DEFAULT_HOURS));
  const [budgetText, setBudgetText] = useState(DEFAULT_BUDGET_USD.toFixed(2));
  const [activationsText, setActivationsText] = useState(String(DEFAULT_MAX_ACTIVATIONS));
  const [checking, setChecking] = useState(false);
  const [preflight, setPreflight] = useState<AutopilotPreflight | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const [checkError, setCheckError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [starting, setStarting] = useState(false);
  const [started, setStarted] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const requestSeq = useRef(0);
  const startGuard = useRef(false);

  const hours = parseHours(hoursText);
  const hoursValid = runUntil !== "hours" || hours !== null;
  const budgetUsd = parseBudget(budgetText);
  const maxActivations = parseActivations(activationsText);
  const budgetValid = runUntil !== "budget" || (budgetUsd !== null && maxActivations !== null);

  function clearCheck() {
    requestSeq.current += 1;
    setPreflight(null);
    setUnavailable(false);
    setCheckError(null);
    setChecking(false);
    setConfirming(false);
    setStarted(false);
    setStartError(null);
  }

  function changeMission(value: string) {
    setMission(value);
    clearCheck();
  }

  function changeRunUntil(value: RunUntil) {
    setRunUntil(value);
    clearCheck();
  }

  function changeHours(value: string) {
    setHoursText(value);
    clearCheck();
  }

  function changeBudget(value: string) {
    setBudgetText(value);
    clearCheck();
  }

  function changeActivations(value: string) {
    setActivationsText(value);
    clearCheck();
  }

  async function check() {
    if (!hoursValid || !budgetValid) return;
    const seq = ++requestSeq.current;
    setChecking(true);
    setPreflight(null);
    setUnavailable(false);
    setCheckError(null);
    setConfirming(false);
    setStarted(false);
    setStartError(null);
    try {
      const answer = await bridge.autopilotPreflight(
        projectId,
        runUntil,
        runUntil === "hours" && hours !== null ? hours : undefined,
      );
      if (seq !== requestSeq.current) return;
      if (answer === null) {
        setPreflight(null);
        setUnavailable(true);
      } else {
        setPreflight(answer);
        setUnavailable(false);
      }
    } catch (err) {
      if (seq !== requestSeq.current) return;
      setPreflight(null);
      setCheckError(String(err instanceof Error ? err.message : err).slice(0, 300));
    } finally {
      if (seq === requestSeq.current) setChecking(false);
    }
  }

  const canStart = preflight !== null && preflight.ok && mission.trim().length > 0 && hoursValid && budgetValid
    && !checking && !starting;

  async function confirmStart() {
    if (!canStart || startGuard.current) return;
    if (runUntil === "hours" && hours === null) return;
    if (runUntil === "budget" && (budgetUsd === null || maxActivations === null)) return;
    startGuard.current = true;
    setStarting(true);
    setStartError(null);
    const plan: AutopilotPlan = {
      mission: mission.trim(),
      runUntil,
      ...(runUntil === "hours" && hours !== null ? { hours } : {}),
      ...(runUntil === "budget" && budgetUsd !== null && maxActivations !== null
        ? { budgetUsd, maxActivations } : {}),
    };
    try {
      await onStart(plan);
      setConfirming(false);
      setStarted(true);
    } catch (err) {
      setConfirming(false);
      setStartError(String(err instanceof Error ? err.message : err).slice(0, 300));
    } finally {
      startGuard.current = false;
      setStarting(false);
    }
  }

  const failures = preflight ? preflight.items.filter((item) => item.state === "fail").length : 0;
  const chosenHours = hours ?? DEFAULT_HOURS;
  const chosenBudget = budgetUsd ?? DEFAULT_BUDGET_USD;
  const chosenActivations = maxActivations ?? DEFAULT_MAX_ACTIVATIONS;

  return (
    <section className="autopilot-screen" aria-label="Autopilot">
      <h2>Autopilot</h2>

      <label className="autopilot-field" htmlFor="autopilot-mission">What should NEXUS work on?</label>
      <textarea
        id="autopilot-mission"
        className="autopilot-mission"
        rows={4}
        value={mission}
        onChange={(e) => changeMission(e.target.value)}
      />

      <fieldset className="autopilot-run-until">
        <legend>Run until</legend>
        {RUN_UNTIL_OPTIONS.map((option) => (
          <label key={option.value} className="autopilot-radio">
            <input
              type="radio"
              name="autopilot-run-until"
              value={option.value}
              checked={runUntil === option.value}
              onChange={() => changeRunUntil(option.value)}
            />
            <span>{option.label}</span>
          </label>
        ))}
      </fieldset>

      {runUntil === "hours" && (
        <div className="autopilot-hours">
          <label htmlFor="autopilot-hours">Hours</label>
          <input
            id="autopilot-hours"
            type="number"
            min={MIN_HOURS}
            max={MAX_HOURS}
            step={1}
            value={hoursText}
            onChange={(e) => changeHours(e.target.value)}
          />
          {hours === null && <p className="error" role="alert">Enter a whole number of hours from 1 to 24.</p>}
        </div>
      )}

      {runUntil === "budget" && (
        <div className="autopilot-budget">
          <div className="autopilot-budget-field">
            <label htmlFor="autopilot-budget">DeepSeek budget (USD)</label>
            <input
              id="autopilot-budget"
              type="number"
              min={MIN_BUDGET_USD}
              max={MAX_BUDGET_USD}
              step={BUDGET_STEP_USD}
              value={budgetText}
              onChange={(e) => changeBudget(e.target.value)}
            />
          </div>
          <div className="autopilot-budget-field">
            <label htmlFor="autopilot-activations">Principal wake-ups</label>
            <input
              id="autopilot-activations"
              type="number"
              min={MIN_ACTIVATIONS}
              max={MAX_ACTIVATIONS}
              step={1}
              value={activationsText}
              onChange={(e) => changeActivations(e.target.value)}
            />
          </div>
          {(budgetUsd === null || maxActivations === null) && (
            <p className="error" role="alert">
              {budgetUsd === null
                ? "Enter a DeepSeek budget from $0.50 to $15.00."
                : "Enter a whole number of principal wake-ups from 1 to 100."}
            </p>
          )}
        </div>
      )}

      <div className="autopilot-actions">
        <button className="btn" onClick={() => void check()} disabled={checking || !hoursValid || !budgetValid}>
          {checking ? "Checking…" : "Check before starting"}
        </button>
      </div>

      {unavailable && (
        <p className="autopilot-unavailable muted" role="status">{AUTOPILOT_PREFLIGHT_UNAVAILABLE}</p>
      )}

      {checkError && <p className="error" role="alert">{checkError}</p>}

      {preflight && (
        <div className="autopilot-preflight">
          {failures > 0 && (
            <p className="autopilot-problem-summary error" role="alert">
              {failures === 1 ? "1 problem must be fixed first" : `${failures} problems must be fixed first`}
            </p>
          )}
          <ul className="autopilot-items" aria-label="Checks before starting">
            {preflight.items.map((item, index) => (
              <li
                key={`${item.key}-${index}`}
                className={`autopilot-item ${ITEM_STATE_CLASS[item.state]}`}
                data-state={item.state}
              >
                <span
                  className="autopilot-item-marker"
                  role="img"
                  aria-label={ITEM_STATE_LABEL[item.state]}
                >
                  {ITEM_MARKER[item.state]}
                </span>
                <span className="autopilot-item-label">{item.label}</span>
                <span className="autopilot-item-detail muted">{item.detail}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="autopilot-actions">
        <button
          className="btn primary"
          disabled={!canStart}
          onClick={() => setConfirming(true)}
        >
          Start
        </button>
      </div>

      {confirming && canStart && (
        <div className="confirm" role="alertdialog" aria-label="Confirm Autopilot start">
          <p>Start Autopilot until {choicePhrase(runUntil, chosenHours, chosenBudget, chosenActivations)}?</p>
          <button
            className="btn primary"
            onClick={() => void confirmStart()}
            disabled={starting}
            autoFocus
          >
            {starting ? "Starting…" : "Confirm start"}
          </button>
          <button
            className="btn ghost"
            onClick={() => setConfirming(false)}
            disabled={starting}
          >
            Cancel
          </button>
        </div>
      )}

      {started && <p className="autopilot-started ok" role="status">Started</p>}
      {startError && <p className="error" role="alert">{startError}</p>}
    </section>
  );
}
