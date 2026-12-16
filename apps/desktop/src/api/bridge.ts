// The only way the UI reaches DCC. The bearer token never enters the webview: the Tauri side performs the
// HTTP calls (DECISIONS D23). Views depend on the `Bridge` interface so they can be tested with `FakeBridge`.
import type { ActivationInfo, CheckpointCreateResult, CheckpointRecord, CheckpointsInfo, CommandKind, CommandReceipt, CommandRecord, ConversationPage,
  CredentialRemoveResult, CredentialService, CredentialServicesInfo, CredentialSetResult,
  DccEvent, EventContent, EventPage, ExecutionInfo, GoalsInfo, GoalTreeInfo, HostInfo, PendingDevice,
  PreviewControlResult, PreviewStatus, PreviewsInfo, ProjectSummary, ProviderPolicyApplyResult, ProviderPolicyEntry,
  ProvidersInfo, RemoteConfirmResult, RuntimeSettingsApplyResult, RuntimeSettingValue, RuntimeSettingsInfo,
  ServiceControlAction, ServiceControlResult, ServicesInfo, Snapshot, TaskDiff, TaskFile, TaskRef, TaskTree,
  VisualCapture, VisualImage } from "./types";

export type Unsubscribe = () => void;
export type ProjectAction = "validate" | "init" | "archive" | "restore" | "list";
/** Launcher actions (Tauri dcc_control). host_discover re-runs read-only discovery of this computer (D59). */
export type ControlAction = "supervisor_start" | "supervisor_stop" | "api_start" | "api_restart" | "host_discover"
  | "autonomy_pause" | "autonomy_resume"  // D139: the owner's "Pause all autonomy" switch
  | "gate_run_anyway"  // D144: the owner's audited override for gates waiting on a busy CPU
  | "provider_resume_deepseek"  // D148: after a top-up, release the DeepSeek credit hold (owner, audited)
  | "nexus_update" | "nexus_rollback";  // CP4: install newer approved work, or go back one version (owner, audited)

/** D139: `GET /v1/autonomy` (read-only; the switch is set through the launcher). */
export interface AutonomyInfo { paused: boolean; since: string | null; reason: string | null }

/** D144: a test gate waiting for the host heavy lane ("lane") or a quiet CPU ("cpu"); `GET /v1/gates` (read-only). */
export interface GateWaiting {
  who: string; kind: "lane" | "cpu"; reason: string | null; head: string | null; since: string | null;
  waited_min: number | null; max_wait_min: number | null; can_run_anyway: boolean | null;
}
export interface GatesInfo { waiting: GateWaiting[] }

/** CP4: the plain-language outcome of updating NEXUS; `GET /v1/update` (read-only). Never carries commit or
 *  snapshot ids: the owner sees labels and words, never a hash. */
export type UpdateStepName = "check" | "gate" | "snapshot" | "promote" | "build_app" | "install_app" | "restart"
  | "verify_app";  // D157: the installed app is launched as the shortcut does and must open and work
export interface UpdateStep {
  name: UpdateStepName; label: string;
  state: "pending" | "running" | "done" | "failed" | "skipped";
  detail: string | null;
}
export interface UpdateVersion { label: string; when: string | null }
export interface UpdateInfo {
  state: "idle" | "running" | "succeeded" | "failed";
  action: "update" | "rollback" | null;
  started_utc: string | null; ended_utc: string | null;
  steps: UpdateStep[];
  /** What is running now. */
  current: UpdateVersion | null;
  /** Newer approved work not yet installed; null means up to date. */
  available: UpdateVersion | null;
  /** null means there is nothing to roll back to. */
  rollback_to: UpdateVersion | null;
  /** The outcome in plain words (a failure reason included). */
  message: string | null;
}

/* ---------------------------------------------------------------------------------------------------------------
 * FINISH_PLAN contracts (2026-12-10). The principal defines and wires these routes/actions; workers build the views
 * against them (FakeBridge below). Everything shown to the owner is plain words: never raw ids or decision numbers.
 * ------------------------------------------------------------------------------------------------------------- */
/** G3: `GET /v1/projects/{id}/merge-status` (read-only). */
export interface MergeStatus {
  integration_branch: string; main_branch: string;
  /** commits on the integration branch not on main, and the reverse (the owner's own work on main, R13) */
  ahead: number; behind: number;
  /** files that would conflict if merged now; empty = clean */
  conflicts: string[];
  main_checked_out: boolean; main_dirty: boolean;
  can_merge: boolean;
  /** why merging is not possible now, in plain words; null when can_merge */
  problem: string | null;
}
/** G3: `GET /v1/projects/{id}/integration-diff` (read-only): the integration branch against main, unified diff text
 *  per file (for `@git-diff-view/react`), bounded. */
export interface IntegrationDiffFile { path: string; status: "added" | "modified" | "deleted" | "renamed"; patch: string }
export interface IntegrationDiff { base: string; head: string; files: IntegrationDiffFile[]; truncated: boolean }
/** Owner actions with arguments (Tauri `owner_action`, audited by the launcher). */
/** D183: an image for the owner's next principal message (PNG/JPEG, ≤5 MB); the id goes in owner_message `attachments`. */
/** D185: the checklist shown before an Autopilot run starts (`GET /v1/projects/{id}/autopilot/preflight`). Fixed
 *  order: principal_wakes, keys_present, toolchain, preconditions, budget, run_until. `ok` is false when any item
 *  fails; warnings allow the start. Labels and details are plain English for the owner. */
export interface PreflightItem { key: string; label: string; state: "ok" | "warn" | "fail"; detail: string }
export interface AutopilotPreflight { ok: boolean; items: PreflightItem[] }
export type RunUntil = "back" | "hours" | "budget" | "done";

export interface AttachmentUpload { mediaType: "image/png" | "image/jpeg"; dataB64: string }

export type OwnerAction = "merge_integration" | "push_main" | "switch_claude_account" | "create_project";
export interface OwnerActionResult { ok: boolean; message: string; details?: Record<string, unknown> }
/** G4: `GET /v1/projects/{id}/git-state` (read-only; the gitstate module's shape). */
export interface GitState {
  branch: string | null; head: string | null; dirty_files: number;
  remote: { name: string | null; url: string | null }; upstream: string | null;
  ahead: number | null; behind: number | null;
  main: { exists: boolean; ahead_of_integration: number | null; behind_integration: number | null };
  integration: { exists: boolean; ahead: number | null; behind: number | null };
  last_fetch_utc: string | null; errors: string[];
}
/** G4: `create_project` arguments. */
export interface ProjectCreateRequest {
  mode: "existing" | "clone" | "new"; id: string;
  path?: string; url?: string; parent?: string; name?: string; template?: string;
  /** brand-new only: also create a private GitHub repository through the owner's Git sign-in (D168-6) */
  github_private_repo?: boolean;
  build_command?: string; test_command?: string; integration_branch?: string; auto_principal?: boolean;
}
/** G4: `GET /v1/toolchain?path=<absolute path>` (read-only): what a Low worker can use for that repository. */
export interface ToolchainInfo { tools: { tool: string; version: string | null; available_at_low: boolean; note: string | null }[] }
/** G6: `GET /v1/projects/{id}/liveness` (read-only). */
export interface LivenessRun {
  kind: "worker" | "principal"; id: string;
  state: "working" | "quiet" | "stalled" | "waiting_lane" | "parked_limit" | "ended";
  reason: string; since_utc: string | null; resume_utc: string | null;
}
export interface LivenessInfo { runs: LivenessRun[] }
/** G5: `GET /v1/claude-accounts` (read-only; usage from Claude Code's own rate-limit events per account folder). */
export interface UsageWindow { utilization: number; resets_utc: string | null; status: string }
export interface ClaudeAccount {
  name: string; signed_in: boolean; active: boolean;
  five_hour: UsageWindow | null; seven_day: UsageWindow | null; observed_utc: string | null;
}
export interface ClaudeAccountsInfo { accounts: ClaudeAccount[]; reserve: number }
/** G7: `GET /v1/providers/deepseek/balance` (read-only; the key never reaches the app). */
export interface DeepSeekBalance {
  available: boolean | null; balances: { currency: string; total: string }[]; checked_utc: string | null; error: string | null;
}
/** G8: `GET /v1/projects/{id}/morning-report?since=<ISO UTC>` (read-only). */
export interface MorningReport {
  since_utc: string;
  done: { task: string; title: string; evidence: string }[];
  rejected: { task: string; reason: string }[];
  parked: { task: string; reason: string }[];
  usage: UsageReport | null;
  hours_unattended: number | null;
  /** D198: the Autopilot run in the window (summary line) and the owner's own problem reports; absent = older API. */
  autopilot?: { active: boolean; limit: string; started_utc: string | null; ended_utc: string | null;
    end_reason: string | null; summary: string } | null;
  problems?: { id: string; utc: string; text: string }[];
}
/** `GET /v1/projects/{id}/owner-decisions` (read-only): the questions the principal parked for the owner
 *  (`<state>/owner-decisions.md`), newest first. `answered` when a later answer names the question. */
export interface OwnerQuestion { id: string; date: string | null; title: string; text: string; answered: boolean;
  /** D190 (OQ1/WR1): true when only the owner can decide it; `route_why` says why in plain words. Absent = older API. */
  owner_only?: boolean; route_why?: string }
export interface OwnerQuestions { questions: OwnerQuestion[] }
/** `GET /v1/owner-actions` (read-only): the owner's own actions from the app (merge, push, account switch, project
 *  setup), newest first, at most 200; the audit trail `<data root>/owner-actions.jsonl`. */
export interface OwnerActionRecord { time_utc: string; action: string; project: string; ok: boolean; message: string }
export interface OwnerActionLog { actions: OwnerActionRecord[] }
/** D175 `GET /v1/projects/{id}/status` (read-only): exactly one honest state. `headline` never says "ready" while
 *  work waits; `blockers` name who must act; `start_mission` says whether a new mission starts now. */
export type HonestState = "working" | "parked" | "waiting" | "stuck" | "idle";
export interface StatusBlocker { task: string | null; waits_for: string; who_must_act: string; detail: string }
export interface HonestStatus {
  state: HonestState; headline: string;
  who: { principal: { model: string; kind: string; account: string | null } | null;
         workers: { task: string; model: string | null; provider: string | null }[] };
  start_mission: { state: "ok" | "warn" | "queue"; text: string };
  blockers: StatusBlocker[];
  /** D178: what Resume acts on (the cause of the state, broadest first), with its label; null when nothing is stopped. */
  resume?: { target: ResumeTarget; label: string } | null;
  /** D188: the active (or last) Autopilot run; null/absent when none or on an older API. */
  autopilot?: AutopilotRun | null;
  /** D190: the "While I'm working" profile while it is on; null/absent otherwise or on an older API. */
  work_profile?: { profile: "working"; until_utc: string; describe: string } | null;
}
export interface AutopilotRun {
  active: boolean; kind: RunUntil | null; limit: string; until_utc: string | null; started_utc: string | null;
  ended_utc: string | null; end_reason: string | null;
}
export type ResumeTarget = "autonomy" | "project" | "principal_paused" | "principal_limit";

/** D148: a provider that refused for lack of credit; `GET /v1/provider-holds` (read-only). */
export interface ProviderHold {
  provider: string; label?: string; since?: string; message?: string; refusals?: number; first?: string;
  last?: string; reason?: string;
}
export interface ProviderHoldsInfo { holds: ProviderHold[] }

/** D152/D154: owner alerts (`GET /v1/alerts`, read-only); they clear themselves when the condition is gone. */
export interface OwnerAlert { id: string; message: string | null; since: string | null; last?: string | null;
  count?: number | null;
  /** D184 (AH1): how serious (missing = action) and which project it belongs to (missing/null = global). */
  severity?: "info" | "warning" | "action" | "stopped"; project?: string | null }
export interface AlertsInfo { alerts: OwnerAlert[] }

/** CP12: one line of the server's usage report (`GET /v1/projects/{id}/usage-report`). `tokens_label` and
 *  `cost_label` are the server's honest words ("measured", "estimated (Kilo price table)", "not measured", …),
 *  carried through unchanged so a figure is never shown without its label. A null `cost` means not measured. */
export interface UsageGroup {
  steps: number;
  input_tokens: number;
  output_tokens: number;
  reasoning_tokens: number;
  cache_read_tokens: number;
  cache_write_tokens: number;
  tokens_label: string;
  cost: number | null;
  cost_label: string;
}
export interface UsageReport {
  totals: UsageGroup;
  by_role: Record<string, UsageGroup>;
  by_model: Record<string, UsageGroup>;
  by_task: Record<string, UsageGroup>;
  notes: string[];
}

export interface StreamStatus {
  state: "connecting" | "live" | "reconnecting" | "closed";
  lastSeq: number;
  detail?: string;
}

export interface Bridge {
  projects(): Promise<ProjectSummary[]>;
  snapshot(projectId: string): Promise<Snapshot>;
  events(projectId: string, after: number, limit?: number, taskId?: string, runId?: string): Promise<EventPage>;
  content(projectId: string, seq: number): Promise<EventContent | null>;
  /** Submit an owner command. Resolves with the inbox receipt ("accepted"), NOT with its execution. */
  command(projectId: string, kind: CommandKind, args: Record<string, unknown>, commandId?: string): Promise<CommandReceipt>;
  commandStatus(projectId: string, commandId: string): Promise<CommandRecord | null>;
  commands(projectId: string, limit?: number): Promise<CommandRecord[]>;
  conversation(projectId: string, after: number): Promise<ConversationPage>;
  /** R25A/D134: the newest `limit` items (ascending), so the Principal view opens on the latest turns instead of
   *  re-reading the whole history. `earlier` says whether older items exist; `first_seq` is the next older cursor. */
  conversationLatest(projectId: string, limit?: number): Promise<ConversationPage>;
  /** R25A/D134: the `limit` items just before `firstSeq` (ascending), for "Show earlier" and the session lookback. */
  conversationBefore(projectId: string, firstSeq: number, limit?: number): Promise<ConversationPage>;
  /** Supervisor/API lifecycle through the DCC launcher (promoted runtime); resolves with the launcher's output. */
  control(action: ControlAction, projectId?: string): Promise<string>;
  /** R22A/D123: the services that take an owner key, with whether one is stored. Names and times only. */
  credentialServices(): Promise<CredentialService[]>;
  /** R22A/D123: store a key typed in the app. The Tauri side sends it to the launcher on stdin; it is never
   *  echoed, logged or returned. Resolves with `{name, stored}`. */
  setCredential(name: string, secret: string): Promise<CredentialSetResult>;
  /** R22A/D123: remove a stored key. Resolves with `{name, removed}`. */
  removeCredential(name: string): Promise<CredentialRemoveResult>;
  /** R22A/D123: keeper, sign-in start and the local API through the launcher (`dcc_control`). Never quotes the
   *  key: these actions carry no credential. */
  serviceControl(action: ServiceControlAction): Promise<ServiceControlResult>;
  /** This computer's identity and last discovered profile (harnesses, local runtimes, hardware). Read-only. */
  host(): Promise<HostInfo>;
  /** Execution options per role (manifests), overrides and last applied configuration (D50). Read-only. */
  execution(projectId: string): Promise<ExecutionInfo>;
  /** Unified diff of a task branch against its base (D41). A missing task resolves to null. Read-only, untrusted. */
  taskDiff(projectId: string, taskId: string): Promise<TaskDiff | null>;
  /** Project onboarding through the DCC launcher (D42): validate writes nothing; init/archive/restore are registry
   *  operations that never move or delete repository files. Resolves with the launcher's stdout (JSON for validate/list). */
  project(action: ProjectAction, args: Record<string, string>): Promise<string>;
  /** Directory listing of a task's branch (or its base) at `path` (D70). Missing task/ref/path resolves to null. */
  taskTree(projectId: string, taskId: string, path?: string, ref?: TaskRef): Promise<TaskTree | null>;
  /** One file of a task's branch (or base), bounded; text is untrusted (D70). Missing resolves to null. */
  taskFile(projectId: string, taskId: string, path: string, ref?: TaskRef): Promise<TaskFile | null>;
  /** Goals with criteria and supervisor-measured evidence (D53). Read-only; completion is never a command. */
  goals(projectId: string): Promise<GoalsInfo>;
  /** The server-built goal hierarchy (R1B), bounded to 500 goals and 6 nesting levels. An older API without this
   *  route resolves to null; the goals panel then builds the tree from `goals()` client-side (model.goalTree). */
  goalTree(projectId: string): Promise<GoalTreeInfo | null>;
  /** Mobile devices that redeemed a pairing link and wait for confirmation, each with the code its phone shows
   *  (D84). Read-only; names, projects and ids are untrusted display data. A missing route (older API) resolves
   *  to an empty list. */
  remotePending(): Promise<PendingDevice[]>;
  /** Confirm a pending device after comparing the code the phone shows (D84). Never rejects: HTTP errors are
   *  mapped to an outcome the view can render. A malformed id or code is rejected locally without a request. */
  remoteConfirm(deviceId: string, code: string): Promise<RemoteConfirmResult>;
  /** R1E: configured previews for the project and this task's status records (D81). Read-only. */
  previews(projectId: string, taskId: string): Promise<PreviewsInfo>;
  /** R13D: keeper health and the service interpreter (`GET /v1/services`). Read-only. An older API without the
   *  route resolves to null so the panel can say the data is not available. */
  services(): Promise<ServicesInfo | null>;
  /** D139: whether the owner paused all autonomy (every project and principal). An older API resolves to null. */
  autonomy(): Promise<AutonomyInfo | null>;
  /** D144: test gates waiting for the host heavy lane or a quiet CPU. An older API resolves to null. */
  gates(): Promise<GatesInfo | null>;
  /** CP4: the NEXUS update/rollback status (`GET /v1/update`). An older API without the route resolves to null. */
  update(): Promise<UpdateInfo | null>;
  /** FINISH_PLAN contracts (see the types above). An older API resolves each read to null. */
  mergeStatus(projectId: string): Promise<MergeStatus | null>;
  integrationDiff(projectId: string): Promise<IntegrationDiff | null>;
  ownerAction(action: OwnerAction, args: Record<string, unknown>, projectId?: string): Promise<OwnerActionResult>;
  gitState(projectId: string): Promise<GitState | null>;
  toolchain(path: string): Promise<ToolchainInfo | null>;
  liveness(projectId: string): Promise<LivenessInfo | null>;
  claudeAccounts(): Promise<ClaudeAccountsInfo | null>;
  deepseekBalance(): Promise<DeepSeekBalance | null>;
  morningReport(projectId: string, sinceUtc?: string): Promise<MorningReport | null>;
  ownerQuestions(projectId: string): Promise<OwnerQuestions | null>;
  ownerActionLog(): Promise<OwnerActionLog | null>;
  honestStatus(projectId: string): Promise<HonestStatus | null>;
  uploadAttachment(projectId: string, image: AttachmentUpload): Promise<{ id: string }>;
  autopilotPreflight(projectId: string, runUntil?: RunUntil, hours?: number): Promise<AutopilotPreflight | null>;
  /** D148: providers out of credit (dispatch to them paused). An older API resolves to null. */
  providerHolds(): Promise<ProviderHoldsInfo | null>;
  /** D152/D154: owner alerts. An older API resolves to null. */
  alerts(): Promise<AlertsInfo | null>;
  /** R14F: the principal activation allowance report (`GET /v1/projects/{id}/activations`, D106). Read-only and
   *  content-free. An older API without the route resolves to null so the panel can say it is not available. */
  activations(projectId: string): Promise<ActivationInfo | null>;
  /** CP12: the server's per-role/model/task usage report (`GET /v1/projects/{id}/usage-report`). An older API
   *  without the route resolves to null so the panel can say it needs a newer NEXUS. Read-only. */
  usageReport(projectId: string, opts?: { since?: string; until?: string; tasks?: string[] }):
    Promise<UsageReport | null>;
  /** R20A/D117: the owner-adjustable runtime settings with effective values and defaults
   *  (`GET /v1/projects/{id}/settings`). Read-only; an older API without the route resolves to null. */
  runtimeSettings(projectId: string): Promise<RuntimeSettingsInfo | null>;
  /** R20A/D113: every provider's usage policy, effective mode, budgets, models and problems
   *  (`GET /v1/providers`). An older API without the route resolves to null. */
  providers(): Promise<ProvidersInfo | null>;
  /** R20A/D117: submit `set_runtime_settings {settings, reason}` through the owner-command path and poll its final
   *  state. Only the keys the caller passes are changed. Never rejects. */
  setRuntimeSettings(projectId: string, settings: Record<string, RuntimeSettingValue>, reason?: string):
    Promise<RuntimeSettingsApplyResult>;
  /** R20A/D113: submit `set_provider_policy {provider, entry, reason}` through the owner-command path and poll its
   *  final state. Never rejects. Credentials are never part of `entry`. */
  setProviderPolicy(projectId: string, provider: string, entry: ProviderPolicyEntry, reason?: string):
    Promise<ProviderPolicyApplyResult>;
  /** R14B: this task's checkpoints and each harness's support level (`GET /v1/projects/{id}/checkpoints?task=`).
   *  Read-only. An older API without the route resolves to null so the panel can say checkpoints are not available. */
  checkpoints(projectId: string, taskId: string): Promise<CheckpointsInfo | null>;
  /** R14B: ask the API to anchor a checkpoint (`POST /v1/projects/{id}/checkpoints`). Never rejects: a refusal keeps
   *  its stable `checkpoints.py` code, and an older API is `unavailable`. */
  createCheckpoint(projectId: string, taskId: string, label: string): Promise<CheckpointCreateResult>;
  /** R1E: start one preview through the Tauri `api_preview_control` route. Never rejects. */
  previewStart(projectId: string, taskId: string, name: string): Promise<PreviewControlResult>;
  /** R1E: stop one preview through the Tauri `api_preview_control` route. Never rejects. */
  previewStop(projectId: string, taskId: string, name: string): Promise<PreviewControlResult>;
  /** Visual captures and their feedback, newest first (D58). Read-only; window titles are untrusted. */
  visualCaptures(projectId: string): Promise<VisualCapture[]>;
  /** One stored PNG of a capture: the original (file omitted) or an annotated variant listed in its feedback.
   *  Unknown capture or file resolves to null. */
  visualImage(projectId: string, captureId: string, file?: string): Promise<VisualImage | null>;
  /** Live events with seq > after, in order, without duplicates; resumes from the last delivered seq. */
  subscribe(projectId: string, after: number, onEvent: (e: DccEvent) => void,
            onStatus: (s: StreamStatus) => void): Unsubscribe;
}

const ID_RE = /^[a-z0-9][a-z0-9-]{1,39}$/;
const TASK_ID_RE = /^[A-Za-z0-9_.-]{1,64}$/;
/** R1E: the same preview-name shape the server validates (`previews.parse_previews`). */
const PREVIEW_NAME_RE = /^[a-z0-9][a-z0-9_-]{0,31}$/;
const PREVIEW_DETAIL_MAX = 300;
export const CAPTURE_ID_RE = /^V-\d{8}T\d{6}-[0-9a-f]{4}$/;
const CAPTURE_FILE_RE = /^V-\d{8}T\d{6}-[0-9a-f]{4}(\.fb\d{1,4})?\.png$/;
/** D84: the pending-device id and the 6-digit device-bound confirmation code accepted by the API. */
export const DEVICE_ID_RE = /^dev-[0-9a-f]{10}$/;
export const CONFIRMATION_CODE_RE = /^[0-9]{6}$/;
const REMOTE_DETAIL_MAX = 300;

export function assertProjectId(id: string): string {
  if (!ID_RE.test(id)) throw new Error(`invalid project id: ${id}`);
  return id;
}

/** R14B: the checkpoint label bound `checkpoints.py` accepts, and the error detail the panel is willing to show. */
const CHECKPOINT_LABEL_MAX = 200;
const CHECKPOINT_DETAIL_MAX = 300;

/** Parse a checkpoint POST body. Returns null when the text is not the documented JSON shape. */
type CheckpointBody = { checkpoint_id?: unknown; error?: unknown; code?: unknown };

function parseCheckpointCreate(text: string): CheckpointCreateResult | null {
  let body: CheckpointBody;
  try {
    body = JSON.parse(text) as CheckpointBody;
  } catch {
    return null;
  }
  if (body && typeof body.checkpoint_id === "string" && body.checkpoint_id !== "") {
    return { outcome: "created", checkpoint_id: body.checkpoint_id };
  }
  if (body && typeof body.code === "string" && body.code !== "") {
    return { outcome: "refused", code: body.code, message: typeof body.error === "string" ? body.error : "" };
  }
  return null;
}

/** `api_checkpoint_create` rejects with `HTTP <code>: <body>` like the other POST routes. A body carrying a stable
 *  checkpoint code is a refusal; a 404 without one is an older API; anything else is a transport failure. */
function checkpointResultFromError(message: string): CheckpointCreateResult {
  const sep = message.indexOf(": ");
  const body = sep >= 0 ? message.slice(sep + 2).trim() : "";
  const parsed = body ? parseCheckpointCreate(body) : null;
  if (parsed) return parsed;
  if (message.startsWith("HTTP 404:")) return { outcome: "unavailable", message: "checkpoints not available" };
  return { outcome: "failed", message: message.slice(0, CHECKPOINT_DETAIL_MAX) };
}

/** R20A: the plain text of a thrown value, bounded for display. */
function errorText(err: unknown, max = 300): string {
  const message = typeof err === "string" ? err : err instanceof Error ? err.message : String(err);
  return message.slice(0, max);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** R20A: a rejected/failed owner command's server error text (bounded), or its state when no text was given. */
function commandError(rec: CommandRecord, max = 300): string {
  const res = rec.result ?? {};
  const error = typeof res.error === "string" ? res.error : "";
  return (error || rec.state).slice(0, max);
}

/** Tauri implementation: `api_get` (GET /v1/... only) and the `api_subscribe` stream bridge. */
export const CONVERSATION_PAGE = 1000;
const CONVERSATION_MAX_PAGES = 50;

/** Follow conversation pages to the newest item; delivery states come from the last page (they are not paged). */
export async function collectConversation(page: (after: number) => Promise<ConversationPage>, after: number,
                                          pageSize = CONVERSATION_PAGE): Promise<ConversationPage> {
  let cursor = after;
  const items: ConversationPage["items"] = [];
  let last: ConversationPage = { items: [], next_after: after, messages: [] };
  for (let i = 0; i < CONVERSATION_MAX_PAGES; i++) {
    last = await page(cursor);
    items.push(...last.items);
    if (last.items.length < pageSize || last.next_after <= cursor) break;
    cursor = last.next_after;
  }
  return { items, next_after: items.length ? items[items.length - 1].seq : after, messages: last.messages };
}

export class TauriBridge implements Bridge {
  private async get<T>(path: string): Promise<T> {
    const { invoke } = await import("@tauri-apps/api/core");
    const text = await invoke<string>("api_get", { path });
    return JSON.parse(text) as T;
  }

  async projects(): Promise<ProjectSummary[]> {
    return (await this.get<{ projects: ProjectSummary[] }>("/v1/projects")).projects;
  }

  snapshot(projectId: string): Promise<Snapshot> {
    return this.get<Snapshot>(`/v1/projects/${assertProjectId(projectId)}/snapshot`);
  }

  events(projectId: string, after: number, limit = 500, taskId?: string, runId?: string): Promise<EventPage> {
    const q = new URLSearchParams({ after: String(after), limit: String(limit) });
    if (taskId) q.set("task", taskId);
    if (runId) q.set("run", runId);
    return this.get<EventPage>(`/v1/projects/${assertProjectId(projectId)}/events?${q}`);
  }

  async command(projectId: string, kind: CommandKind, args: Record<string, unknown>,
                commandId: string = newCommandId()): Promise<CommandReceipt> {
    const { invoke } = await import("@tauri-apps/api/core");
    const text = await invoke<string>("api_post_command", {
      projectId: assertProjectId(projectId), body: JSON.stringify({ command_id: commandId, kind, args }),
    });
    return JSON.parse(text) as CommandReceipt;
  }

  async commandStatus(projectId: string, commandId: string): Promise<CommandRecord | null> {
    try {
      return await this.get<CommandRecord>(`/v1/projects/${assertProjectId(projectId)}/commands/${encodeURIComponent(commandId)}`);
    } catch {
      return null;
    }
  }

  async commands(projectId: string, limit = 50): Promise<CommandRecord[]> {
    return (await this.get<{ commands: CommandRecord[] }>(`/v1/projects/${assertProjectId(projectId)}/commands?limit=${limit}`)).commands;
  }

  host(): Promise<HostInfo> {
    return this.get<HostInfo>("/v1/host");
  }

  async control(action: ControlAction, projectId?: string): Promise<string> {
    const { invoke } = await import("@tauri-apps/api/core");
    return invoke<string>("dcc_control", { action, projectId: projectId ?? null });
  }

  /** R22A/D123: `credential_services` prints `{"services": [...]}`; the key value is never part of it. */
  async credentialServices(): Promise<CredentialService[]> {
    const { invoke } = await import("@tauri-apps/api/core");
    const text = await invoke<string>("credential_services");
    const body = JSON.parse(text) as CredentialServicesInfo;
    return body.services ?? [];
  }

  /** R22A/D123: `credential_set({name, secret})` sends the key to the Tauri side, which passes it to the launcher
   *  on stdin and returns only `{name, stored}` (never the key). */
  async setCredential(name: string, secret: string): Promise<CredentialSetResult> {
    const { invoke } = await import("@tauri-apps/api/core");
    const text = await invoke<string>("credential_set", { name, secret });
    return JSON.parse(text) as CredentialSetResult;
  }

  async removeCredential(name: string): Promise<CredentialRemoveResult> {
    const { invoke } = await import("@tauri-apps/api/core");
    const text = await invoke<string>("credential_remove", { name });
    return JSON.parse(text) as CredentialRemoveResult;
  }

  /** R22A/D123: the keeper/sign-in actions print JSON; `api_start`/`api_restart` print a sentence. Both are typed
   *  as `ServiceControlResult`, with the sentence in `message`. Launcher failures reject and surface to the caller. */
  async serviceControl(action: ServiceControlAction): Promise<ServiceControlResult> {
    const { invoke } = await import("@tauri-apps/api/core");
    const text = await invoke<string>("dcc_control", { action, projectId: null });
    try {
      const parsed = JSON.parse(text) as unknown;
      if (isRecord(parsed)) return parsed as ServiceControlResult;
    } catch {
      // A plain-text answer (the API lifecycle actions); carry it through.
    }
    return { message: text.trim() };
  }

  execution(projectId: string): Promise<ExecutionInfo> {
    return this.get<ExecutionInfo>(`/v1/projects/${assertProjectId(projectId)}/execution`);
  }

  async taskDiff(projectId: string, taskId: string): Promise<TaskDiff | null> {
    if (!TASK_ID_RE.test(taskId)) throw new Error(`invalid task id: ${taskId}`);
    const pid = assertProjectId(projectId);
    try {
      return await this.get<TaskDiff>(`/v1/projects/${pid}/tasks/${encodeURIComponent(taskId)}/diff`);
    } catch (err) {
      // `api_get` rejects with the plain string `HTTP <code>: <body>`; only a missing task is "no diff".
      const message = typeof err === "string" ? err : err instanceof Error ? err.message : String(err);
      if (message.startsWith("HTTP 404:")) return null;
      throw err;
    }
  }

  async project(action: ProjectAction, args: Record<string, string>): Promise<string> {
    const { invoke } = await import("@tauri-apps/api/core");
    return invoke<string>("dcc_project", { action, args });
  }

  goals(projectId: string): Promise<GoalsInfo> {
    return this.get<GoalsInfo>(`/v1/projects/${assertProjectId(projectId)}/goals`);
  }

  /** R1B: the bounded server-built hierarchy. `getOrNull` maps an older API's 404 to null, so the panel can fall
   *  back to the client-side `goalTree(goals)` it already renders. */
  goalTree(projectId: string): Promise<GoalTreeInfo | null> {
    return this.getOrNull<GoalTreeInfo>(`/v1/projects/${assertProjectId(projectId)}/goals/tree`);
  }

  private async getOrNull<T>(path: string): Promise<T | null> {
    try {
      return await this.get<T>(path);
    } catch (err) {
      const message = typeof err === "string" ? err : err instanceof Error ? err.message : String(err);
      if (message.startsWith("HTTP 404:")) return null;
      throw err;
    }
  }

  taskTree(projectId: string, taskId: string, path = "", ref: TaskRef = "branch"): Promise<TaskTree | null> {
    if (!TASK_ID_RE.test(taskId)) throw new Error(`invalid task id: ${taskId}`);
    const q = new URLSearchParams({ path, ref });
    return this.getOrNull<TaskTree>(`/v1/projects/${assertProjectId(projectId)}/tasks/${encodeURIComponent(taskId)}/tree?${q}`);
  }

  taskFile(projectId: string, taskId: string, path: string, ref: TaskRef = "branch"): Promise<TaskFile | null> {
    if (!TASK_ID_RE.test(taskId)) throw new Error(`invalid task id: ${taskId}`);
    const q = new URLSearchParams({ path, ref });
    return this.getOrNull<TaskFile>(`/v1/projects/${assertProjectId(projectId)}/tasks/${encodeURIComponent(taskId)}/file?${q}`);
  }

  /** R1E: the read is a normal GET. An invalid task id is refused locally before any request. */
  previews(projectId: string, taskId: string): Promise<PreviewsInfo> {
    if (!TASK_ID_RE.test(taskId)) throw new Error(`invalid task id: ${taskId}`);
    return this.get<PreviewsInfo>(`/v1/projects/${assertProjectId(projectId)}/tasks/${encodeURIComponent(taskId)}/previews`);
  }

  /** R13D: keeper/service health. An older API without the route answers 404, which `getOrNull` maps to null. */
  services(): Promise<ServicesInfo | null> {
    return this.getOrNull<ServicesInfo>("/v1/services");
  }

  autonomy(): Promise<AutonomyInfo | null> {
    return this.getOrNull<AutonomyInfo>("/v1/autonomy");
  }

  gates(): Promise<GatesInfo | null> {
    return this.getOrNull<GatesInfo>("/v1/gates");
  }

  /** CP4: the update status. An older API without the route answers 404, which `getOrNull` maps to null. */
  update(): Promise<UpdateInfo | null> {
    return this.getOrNull<UpdateInfo>("/v1/update");
  }

  mergeStatus(projectId: string): Promise<MergeStatus | null> {
    return this.getOrNull<MergeStatus>(`/v1/projects/${assertProjectId(projectId)}/merge-status`);
  }
  integrationDiff(projectId: string): Promise<IntegrationDiff | null> {
    return this.getOrNull<IntegrationDiff>(`/v1/projects/${assertProjectId(projectId)}/integration-diff`);
  }
  async ownerAction(action: OwnerAction, args: Record<string, unknown>, projectId?: string): Promise<OwnerActionResult> {
    const { invoke } = await import("@tauri-apps/api/core");
    const text = await invoke<string>("owner_action", { action, projectId: projectId ?? null, args: JSON.stringify(args) });
    return JSON.parse(text) as OwnerActionResult;
  }
  gitState(projectId: string): Promise<GitState | null> {
    return this.getOrNull<GitState>(`/v1/projects/${assertProjectId(projectId)}/git-state`);
  }
  toolchain(path: string): Promise<ToolchainInfo | null> {
    return this.getOrNull<ToolchainInfo>(`/v1/toolchain?path=${encodeURIComponent(path)}`);
  }
  liveness(projectId: string): Promise<LivenessInfo | null> {
    return this.getOrNull<LivenessInfo>(`/v1/projects/${assertProjectId(projectId)}/liveness`);
  }
  claudeAccounts(): Promise<ClaudeAccountsInfo | null> {
    return this.getOrNull<ClaudeAccountsInfo>("/v1/claude-accounts");
  }
  deepseekBalance(): Promise<DeepSeekBalance | null> {
    return this.getOrNull<DeepSeekBalance>("/v1/providers/deepseek/balance");
  }
  morningReport(projectId: string, sinceUtc?: string): Promise<MorningReport | null> {
    const q = sinceUtc ? `?since=${encodeURIComponent(sinceUtc)}` : "";
    return this.getOrNull<MorningReport>(`/v1/projects/${assertProjectId(projectId)}/morning-report${q}`);
  }
  ownerQuestions(projectId: string): Promise<OwnerQuestions | null> {
    return this.getOrNull<OwnerQuestions>(`/v1/projects/${assertProjectId(projectId)}/owner-decisions`);
  }
  ownerActionLog(): Promise<OwnerActionLog | null> {
    return this.getOrNull<OwnerActionLog>("/v1/owner-actions");
  }
  honestStatus(projectId: string): Promise<HonestStatus | null> {
    return this.getOrNull<HonestStatus>(`/v1/projects/${assertProjectId(projectId)}/status`);
  }
  autopilotPreflight(projectId: string, runUntil?: RunUntil, hours?: number): Promise<AutopilotPreflight | null> {
    const q = new URLSearchParams();
    if (runUntil) q.set("run_until", runUntil);
    if (hours !== undefined) q.set("hours", String(hours));
    const qs = q.toString();
    return this.getOrNull<AutopilotPreflight>(`/v1/projects/${assertProjectId(projectId)}/autopilot/preflight${qs ? `?${qs}` : ""}`);
  }
  async uploadAttachment(projectId: string, image: AttachmentUpload): Promise<{ id: string }> {
    const { invoke } = await import("@tauri-apps/api/core");
    const text = await invoke<string>("api_post_attachment", {
      projectId: assertProjectId(projectId), mediaType: image.mediaType, dataB64: image.dataB64,
    });
    return JSON.parse(text) as { id: string };
  }

  providerHolds(): Promise<ProviderHoldsInfo | null> {
    return this.getOrNull<ProviderHoldsInfo>("/v1/provider-holds");
  }

  alerts(): Promise<AlertsInfo | null> {
    return this.getOrNull<AlertsInfo>("/v1/alerts");
  }

  /** R14F: the principal activation report. An older API without the route answers 404, mapped to null. */
  activations(projectId: string): Promise<ActivationInfo | null> {
    return this.getOrNull<ActivationInfo>(`/v1/projects/${assertProjectId(projectId)}/activations`);
  }

  /** CP12: the usage report. `since`/`until` are ISO UTC and `tasks` a comma-separated id list; the query string
   *  is URL-encoded. An older API without the route answers 404, which `getOrNull` maps to null. */
  usageReport(projectId: string, opts: { since?: string; until?: string; tasks?: string[] } = {}):
    Promise<UsageReport | null> {
    const q = new URLSearchParams();
    if (opts.since) q.set("since", opts.since);
    if (opts.until) q.set("until", opts.until);
    if (opts.tasks && opts.tasks.length > 0) q.set("tasks", opts.tasks.join(","));
    const suffix = q.toString() ? `?${q}` : "";
    return this.getOrNull<UsageReport>(`/v1/projects/${assertProjectId(projectId)}/usage-report${suffix}`);
  }

  /** R20A/D117: the runtime settings registry with effective values. An older API answers 404, mapped to null. */
  runtimeSettings(projectId: string): Promise<RuntimeSettingsInfo | null> {
    return this.getOrNull<RuntimeSettingsInfo>(`/v1/projects/${assertProjectId(projectId)}/settings`);
  }

  /** R20A/D113: the provider policy report. An older API answers 404, mapped to null. */
  providers(): Promise<ProvidersInfo | null> {
    return this.getOrNull<ProvidersInfo>("/v1/providers");
  }

  /** Read one owner command's record until it reaches a terminal state, or return null after `waitMs`. */
  private async pollCommand(projectId: string, commandId: string, waitMs: number,
                            pollMs: number): Promise<CommandRecord | null> {
    const end = Date.now() + waitMs;
    for (;;) {
      const rec = await this.commandStatus(projectId, commandId);
      if (rec && (rec.state === "succeeded" || rec.state === "rejected" || rec.state === "failed")) return rec;
      if (Date.now() >= end) return null;
      await new Promise((r) => setTimeout(r, pollMs));
    }
  }

  /** R20A/D117: `set_runtime_settings` through the owner-command path (same validation, rate limit and audit as
   *  every owner command), then read the command's result. Resolves with a typed outcome and never rejects. */
  async setRuntimeSettings(projectId: string, settings: Record<string, RuntimeSettingValue>, reason = "",
                           waitMs = 15000, pollMs = 300): Promise<RuntimeSettingsApplyResult> {
    if (!ID_RE.test(projectId) || !settings || Object.keys(settings).length === 0) {
      return { outcome: "failed", message: "invalid runtime settings request" };
    }
    const commandId = newCommandId();
    const args: Record<string, unknown> = { settings };
    if (reason.trim()) args.reason = reason.trim();
    try {
      await this.command(projectId, "set_runtime_settings", args, commandId);
    } catch (err) {
      return { outcome: "failed", message: errorText(err) };
    }
    const rec = await this.pollCommand(projectId, commandId, waitMs, pollMs);
    if (!rec) {
      return { outcome: "failed", message: "queued: no supervisor answered yet; the command stays in the inbox" };
    }
    if (rec.state === "succeeded") {
      const res = (rec.result ?? {}) as { before?: unknown; after?: unknown; applies?: unknown };
      return {
        outcome: "applied",
        before: isRecord(res.before) ? res.before : {},
        after: isRecord(res.after) ? res.after : (settings as Record<string, unknown>),
        applies: typeof res.applies === "string" && res.applies ? res.applies : "next supervisor tick (no restart)",
      };
    }
    return { outcome: rec.state === "rejected" ? "rejected" : "failed", message: commandError(rec) };
  }

  /** R20A/D113: `set_provider_policy` through the owner-command path, then read the command's result. Resolves with
   *  a typed outcome and never rejects; the result note repeats that budgets are estimates. */
  async setProviderPolicy(projectId: string, provider: string, entry: ProviderPolicyEntry, reason = "",
                          waitMs = 15000, pollMs = 300): Promise<ProviderPolicyApplyResult> {
    const name = provider.trim();
    if (!ID_RE.test(projectId) || !name || !entry || !entry.mode || !entry.mechanism) {
      return { outcome: "failed", message: "invalid provider policy request" };
    }
    const commandId = newCommandId();
    const args: Record<string, unknown> = { provider: name, entry };
    if (reason.trim()) args.reason = reason.trim();
    try {
      await this.command(projectId, "set_provider_policy", args, commandId);
    } catch (err) {
      return { outcome: "failed", message: errorText(err) };
    }
    const rec = await this.pollCommand(projectId, commandId, waitMs, pollMs);
    if (!rec) {
      return { outcome: "failed", message: "queued: no supervisor answered yet; the command stays in the inbox" };
    }
    if (rec.state === "succeeded") {
      const res = (rec.result ?? {}) as { provider?: unknown; before?: unknown; after?: unknown; note?: unknown };
      return {
        outcome: "applied",
        provider: typeof res.provider === "string" ? res.provider : name,
        before: typeof res.before === "string" ? res.before : "legacy",
        after: typeof res.after === "string" ? res.after : entry.mode,
        note: typeof res.note === "string" && res.note
          ? res.note : "budgets are estimates; provider billing is authoritative",
      };
    }
    return { outcome: rec.state === "rejected" ? "rejected" : "failed", message: commandError(rec) };
  }

  /** R14B: the task's checkpoints. An older API without the route answers 404, which `getOrNull` maps to null. */
  async checkpoints(projectId: string, taskId: string): Promise<CheckpointsInfo | null> {
    if (!TASK_ID_RE.test(taskId)) throw new Error(`invalid task id: ${taskId}`);
    const q = new URLSearchParams({ task: taskId });
    return this.getOrNull<CheckpointsInfo>(`/v1/projects/${assertProjectId(projectId)}/checkpoints?${q}`);
  }

  /** R14B/D111: create a checkpoint through the owner-command path (`checkpoint_create` via `api_post_command`, the
   *  same validation, rate limit and audit as every owner command), then read that command's result. Resolves with a
   *  typed outcome and never rejects: a refusal keeps its stable `checkpoints.py` code; an API that does not know the
   *  command is `unavailable`; no answer within the wait (no supervisor running) is `failed` with the reason. */
  async createCheckpoint(projectId: string, taskId: string, label: string,
                         waitMs = 15000, pollMs = 300): Promise<CheckpointCreateResult> {
    if (!ID_RE.test(projectId) || !TASK_ID_RE.test(taskId) || label.length > CHECKPOINT_LABEL_MAX) {
      return { outcome: "failed", message: "invalid checkpoint request" };
    }
    const commandId = newCommandId();
    try {
      await this.command(projectId, "checkpoint_create", label ? { task: taskId, label } : { task: taskId }, commandId);
    } catch (err) {
      const message = typeof err === "string" ? err : err instanceof Error ? err.message : String(err);
      if (message.startsWith("HTTP 400:") && message.includes("checkpoint_create")) {
        return { outcome: "unavailable", message: "checkpoints not available" };
      }
      return checkpointResultFromError(message);
    }
    const end = Date.now() + waitMs;
    for (;;) {
      const rec = await this.commandStatus(projectId, commandId);
      if (rec && (rec.state === "succeeded" || rec.state === "rejected" || rec.state === "failed")) {
        const res = (rec.result ?? {}) as { checkpoint_id?: unknown; error?: unknown; code?: unknown };
        if (rec.state === "succeeded" && typeof res.checkpoint_id === "string" && res.checkpoint_id) {
          return { outcome: "created", checkpoint_id: res.checkpoint_id };
        }
        const message = String(res.error ?? rec.state).slice(0, 300);
        return typeof res.code === "string" && res.code
          ? { outcome: "refused", code: res.code, message }
          : { outcome: "failed", message };
      }
      if (Date.now() >= end) {
        return { outcome: "failed", message: "queued: no supervisor answered yet; the command stays in the inbox" };
      }
      await new Promise((r) => setTimeout(r, pollMs));
    }
  }

  previewStart(projectId: string, taskId: string, name: string): Promise<PreviewControlResult> {
    return this.previewControl(projectId, taskId, name, "start");
  }

  previewStop(projectId: string, taskId: string, name: string): Promise<PreviewControlResult> {
    return this.previewControl(projectId, taskId, name, "stop");
  }

  /** The webview has no generic POST/DELETE route; the dedicated Tauri command `api_preview_control` performs it.
   *  Its error convention matches `api_post_command`: body text on 2xx, `HTTP <code>: <body>` on an HTTP error,
   *  another string otherwise. Every outcome is typed and resolved; this never rejects. */
  private async previewControl(projectId: string, taskId: string, name: string,
                               action: "start" | "stop"): Promise<PreviewControlResult> {
    try {
      if (!ID_RE.test(projectId)) throw new Error(`invalid project id: ${projectId}`);
      if (!TASK_ID_RE.test(taskId)) throw new Error(`invalid task id: ${taskId}`);
      if (!PREVIEW_NAME_RE.test(name)) throw new Error(`invalid preview name: ${name}`);
      const { invoke } = await import("@tauri-apps/api/core");
      const text = await invoke<string>("api_preview_control", { projectId, taskId, name, action });
      let preview: PreviewStatus | undefined;
      try {
        preview = JSON.parse(text) as PreviewStatus;
      } catch {
        // The API answers JSON; an unexpected 2xx body still means the request succeeded.
      }
      return { outcome: action === "start" ? "started" : "stopped", preview };
    } catch (err) {
      const message = typeof err === "string" ? err : err instanceof Error ? err.message : String(err);
      const detail = message.slice(0, PREVIEW_DETAIL_MAX);
      if (message.startsWith("HTTP 503:")) return { outcome: "unconfigured", detail };
      if (message.startsWith("HTTP 409:")) return { outcome: "conflict", detail };
      if (message.startsWith("HTTP 404:")) return { outcome: "not_found", detail };
      if (message.startsWith("HTTP 429:")) return { outcome: "rate_limited", detail };
      return { outcome: "failed", detail };
    }
  }

  async remotePending(): Promise<PendingDevice[]> {
    const body = await this.getOrNull<{ pending: PendingDevice[] }>("/v1/remote/pending");
    return body?.pending ?? [];
  }

  /** G6h: the webview has no generic POST command (Tauri's `api_post_command` is bound to project commands), so
   *  the desktop confirm goes through the dedicated `api_remote_confirm` command. Its error convention matches
   *  `api_post_command`: the response body text on 2xx, `HTTP <code>: <body>` on an HTTP error, another string
   *  otherwise (unknown command, unreachable API). Unknown command therefore maps to `failed`, never to a crash. */
  async remoteConfirm(deviceId: string, code: string): Promise<RemoteConfirmResult> {
    if (!DEVICE_ID_RE.test(deviceId) || !CONFIRMATION_CODE_RE.test(code)) {
      return { outcome: "invalid", detail: "device_id and a 6-digit confirmation_code are required" };
    }
    const { invoke } = await import("@tauri-apps/api/core");
    try {
      const text = await invoke<string>("api_remote_confirm", { deviceId, confirmationCode: code });
      let confirmedId = deviceId;
      try {
        const body = JSON.parse(text) as { device_id?: unknown };
        if (typeof body?.device_id === "string") confirmedId = body.device_id;
      } catch {
        // The API always answers JSON; an unexpected body still means the request succeeded.
      }
      return { outcome: "confirmed", device_id: confirmedId };
    } catch (err) {
      const message = typeof err === "string" ? err : err instanceof Error ? err.message : String(err);
      const detail = message.slice(0, REMOTE_DETAIL_MAX);
      if (message.startsWith("HTTP 409:")) return { outcome: "mismatch", detail };
      if (message.startsWith("HTTP 400:")) return { outcome: "invalid", detail };
      if (message.startsWith("HTTP 429:")) return { outcome: "rate_limited", detail };
      return { outcome: "failed", detail };
    }
  }

  async visualCaptures(projectId: string): Promise<VisualCapture[]> {
    return (await this.get<{ captures: VisualCapture[] }>(`/v1/projects/${assertProjectId(projectId)}/visual`)).captures;
  }

  async visualImage(projectId: string, captureId: string, file?: string): Promise<VisualImage | null> {
    if (!CAPTURE_ID_RE.test(captureId) || (file !== undefined && !CAPTURE_FILE_RE.test(file))) {
      throw new Error(`invalid capture reference: ${captureId} ${file ?? ""}`);
    }
    const q = file ? `?file=${encodeURIComponent(file)}` : "";
    try {
      return await this.get<VisualImage>(`/v1/projects/${assertProjectId(projectId)}/visual/${captureId}/image${q}`);
    } catch (err) {
      const message = typeof err === "string" ? err : err instanceof Error ? err.message : String(err);
      if (message.startsWith("HTTP 404:")) return null;
      throw err;
    }
  }

  /** All conversation items after `after`, newest included: the API pages by 1000, so follow `next_after` until a
   *  short page (bounded). Found in Mission 04 W2 review: a long history hid every message after the first page. */
  async conversation(projectId: string, after: number): Promise<ConversationPage> {
    return collectConversation((a) => this.get<ConversationPage>(
      `/v1/projects/${assertProjectId(projectId)}/conversation?after=${a}&limit=${CONVERSATION_PAGE}`), after);
  }

  /** R25A/D134: the newest page. `before` = the largest safe integer, so every stored item qualifies and the API
   *  returns the last `limit` (ascending) rather than the first. */
  conversationLatest(projectId: string, limit = 500): Promise<ConversationPage> {
    return this.conversationBefore(projectId, Number.MAX_SAFE_INTEGER, limit);
  }

  /** R25A/D134: the page immediately older than `firstSeq` (the API's `first_seq` from the page above it). */
  conversationBefore(projectId: string, firstSeq: number, limit = 500): Promise<ConversationPage> {
    const q = new URLSearchParams({ before: String(firstSeq), limit: String(limit) });
    return this.get<ConversationPage>(`/v1/projects/${assertProjectId(projectId)}/conversation?${q}`);
  }

  async content(projectId: string, seq: number): Promise<EventContent | null> {
    try {
      return await this.get<EventContent>(`/v1/projects/${assertProjectId(projectId)}/events/${seq}/content`);
    } catch {
      return null;
    }
  }

  subscribe(projectId: string, after: number, onEvent: (e: DccEvent) => void,
            onStatus: (s: StreamStatus) => void): Unsubscribe {
    let closed = false;
    let lastSeq = after;
    let unlisten: (() => void) | null = null;
    const streamId = `${assertProjectId(projectId)}-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    (async () => {
      const { invoke } = await import("@tauri-apps/api/core");
      const { listen } = await import("@tauri-apps/api/event");
      unlisten = await listen<{ stream: string; kind: string; data?: string; detail?: string }>(
        "dcc-stream", (msg) => {
          const m = msg.payload;
          if (closed || m.stream !== streamId) return;
          if (m.kind === "event" && m.data) {
            const e = JSON.parse(m.data) as DccEvent;
            if (e.seq <= lastSeq) return; // replay after reconnect: drop duplicates
            lastSeq = e.seq;
            onEvent(e);
          } else if (m.kind === "status") {
            onStatus({ state: (m.detail as StreamStatus["state"]) ?? "live", lastSeq });
          }
        });
      onStatus({ state: "connecting", lastSeq });
      await invoke("api_subscribe", { stream: streamId, projectId, after });
    })().catch((err) => onStatus({ state: "closed", lastSeq, detail: String(err) }));
    return () => {
      closed = true;
      unlisten?.();
      import("@tauri-apps/api/core").then(({ invoke }) => invoke("api_unsubscribe", { stream: streamId }))
        .catch(() => undefined);
    };
  }
}

/** Client-generated command id (idempotency key): a retry of the same submission reuses it. */
export function newCommandId(): string {
  const r = typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID()
    : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
  return `ui-${r}`;
}

/** In-memory bridge for tests and the explicitly labelled demo mode (never used for real state). */
export class FakeBridge implements Bridge {
  constructor(public data: { projects: ProjectSummary[]; snapshots: Record<string, Snapshot>;
                             events: Record<string, DccEvent[]>; content?: Record<string, EventContent>;
                             commands?: CommandRecord[]; conversation?: Record<string, ConversationPage>;
                             execution?: Record<string, ExecutionInfo>; diffs?: Record<string, TaskDiff>;
                             visual?: Record<string, VisualCapture[]>; images?: Record<string, VisualImage>;
                             goals?: Record<string, GoalsInfo>; host?: HostInfo;
                             goalTrees?: Record<string, GoalTreeInfo>;
                             trees?: Record<string, TaskTree>; files?: Record<string, TaskFile>;
                             remotePending?: PendingDevice[];
                             previews?: Record<string, PreviewsInfo>;
                             /** R13D: the `GET /v1/services` payload; null/absent = old API without the route. */
                             servicesInfo?: ServicesInfo | null;
                             /** D139: the autonomy switch; absent = old API without the route. */
                             autonomyInfo?: AutonomyInfo | null;
                             /** D144: waiting gates; absent = old API without the route. */
                             gatesInfo?: GatesInfo | null;
                             /** CP4: the update/rollback status; null/absent = old API without the route. A test
                              *  may replace it between polls to drive every state. */
                             updateInfo?: UpdateInfo | null;
                             /** D148: provider holds; absent = old API without the route. */
                             providerHoldsInfo?: ProviderHoldsInfo | null;
                             /** D152/D154: owner alerts; absent = old API without the route. */
                             alertsInfo?: AlertsInfo | null;
                             /** R14B: checkpoint payloads keyed "<project>:<task>"; null/absent = old API. */
                             checkpointsInfo?: Record<string, CheckpointsInfo | null>;
                             /** R14F: activation reports keyed by project id; null/absent = old API without the route. */
                             activationsInfo?: Record<string, ActivationInfo | null>;
                             /** FINISH_PLAN contracts; each keyed by project id where per project; absent = old API. */
                             mergeStatusInfo?: Record<string, MergeStatus | null>;
                             integrationDiffInfo?: Record<string, IntegrationDiff | null>;
                             gitStateInfo?: Record<string, GitState | null>;
                             toolchainInfo?: ToolchainInfo | null;
                             livenessInfo?: Record<string, LivenessInfo | null>;
                             claudeAccountsInfo?: ClaudeAccountsInfo | null;
                             deepseekBalanceInfo?: DeepSeekBalance | null;
                             morningReportInfo?: Record<string, MorningReport | null>;
                             ownerQuestionsInfo?: Record<string, OwnerQuestions | null>;
                             ownerActionLogInfo?: OwnerActionLog | null;
                             honestStatusInfo?: Record<string, HonestStatus | null>;
                             /** the answer the fake gives to ownerAction (default ok); every call is recorded */
                             ownerActionResult?: OwnerActionResult;
                             ownerActionCalls?: { action: OwnerAction; args: Record<string, unknown>; projectId?: string }[];
                             /** D183: every uploadAttachment call is recorded; ids are 32 zero-padded digits + .png/.jpg */
                             uploads?: { projectId: string; image: AttachmentUpload }[];
                             /** D185: the preflight answer per project (absent = old API); every call is recorded */
                             preflightInfo?: Record<string, AutopilotPreflight | null>;
                             preflightCalls?: { projectId: string; runUntil?: RunUntil; hours?: number }[];
                             /** CP12: the server usage report keyed by project id; null/absent = old API. */
                             usageReportInfo?: Record<string, UsageReport | null>;
                             /** R20A/D117: runtime settings reports keyed by project id; absent = old API. */
                             runtimeSettingsInfo?: Record<string, RuntimeSettingsInfo | null>;
                             /** R20A/D113: the provider policy report; null/absent = old API without the route. */
                             providersInfo?: ProvidersInfo | null;
                             /** R22A/D123: the services that take a key; absent = an empty list. */
                             credentialServicesInfo?: CredentialService[];
                             /** R22A/D123: the seeded keeper state; absent = disabled and not running. */
                             keeperInfo?: ServiceControlResult;
                             /** R22A/D123: the seeded sign-in start state; absent = off. */
                             autostartInfo?: boolean }) {
    this.pendingDevices = (data.remotePending ?? []).map((d) => ({ ...d }));
    this.keeperState = { enabled: false, running: false, ...(data.keeperInfo ?? {}) };
    this.autostartState = data.autostartInfo ?? false;
  }

  /** Mutable pending list: a successful confirm removes the device; a test may push a device for a poll. */
  pendingDevices: PendingDevice[];
  /** Every confirm attempt, in order. */
  remoteConfirms: { deviceId: string; code: string }[] = [];
  /** Test helper: force an outcome (e.g. a mismatch or a transport failure) instead of the code check. */
  remoteConfirmError: RemoteConfirmResult | null = null;

  async remotePending(): Promise<PendingDevice[]> {
    return this.pendingDevices.map((d) => ({ ...d }));
  }

  async remoteConfirm(deviceId: string, code: string): Promise<RemoteConfirmResult> {
    this.remoteConfirms.push({ deviceId, code });
    if (this.remoteConfirmError) return this.remoteConfirmError;
    const i = this.pendingDevices.findIndex((d) => d.device_id === deviceId);
    if (i < 0 || this.pendingDevices[i].confirmation_code !== code) {
      return { outcome: "mismatch", detail: "confirmation code does not match" };
    }
    this.pendingDevices.splice(i, 1);
    return { outcome: "confirmed", device_id: deviceId };
  }

  submitted: { projectId: string; kind: CommandKind; args: Record<string, unknown>; commandId: string }[] = [];

  async command(projectId: string, kind: CommandKind, args: Record<string, unknown>, commandId = newCommandId()) {
    this.submitted.push({ projectId, kind, args, commandId });
    return { command_id: commandId, state: "accepted" as const, duplicate: false, supervisor_running: true,
             note: "accepted into the inbox; the supervisor executes it" };
  }
  controls: { action: string; projectId?: string }[] = [];
  /** Test helper: make a control action reject, to simulate a launcher failure. */
  controlErrors: Partial<Record<ControlAction, string>> = {};
  async host(): Promise<HostInfo> {
    return this.data.host ?? { identity: null, profile: null, stale_hint: "not discovered yet" };
  }
  async control(action: ControlAction, projectId?: string) {
    this.controls.push({ action, projectId });
    const error = this.controlErrors[action];
    if (error) throw new Error(error);
    if (action === "autonomy_pause") this.data.autonomyInfo = { paused: true, since: "2026-12-08T10:00:00Z", reason: "owner" };
    if (action === "autonomy_resume") this.data.autonomyInfo = { paused: false, since: null, reason: null };
    if (action === "provider_resume_deepseek" && this.data.providerHoldsInfo) {
      this.data.providerHoldsInfo = { holds: this.data.providerHoldsInfo.holds.filter((h) => h.provider !== "deepseek") };
    }
    if (action === "gate_run_anyway" && this.data.gatesInfo) {
      this.data.gatesInfo = { waiting: this.data.gatesInfo.waiting.filter((w) => w.kind !== "cpu") };
    }
    // CP4: the owner's update/rollback start in the background; the panel then polls `update()`. The fake moves the
    // seeded status to "running" so a test can see the switch and keep polling; a test seeds any outcome it needs.
    if ((action === "nexus_update" || action === "nexus_rollback") && this.data.updateInfo) {
      this.data.updateInfo = {
        ...this.data.updateInfo,
        state: "running",
        action: action === "nexus_update" ? "update" : "rollback",
        started_utc: "2026-12-09T19:00:00Z",
        ended_utc: null,
        message: null,
      };
    }
    return `${action} ok`;
  }

  /** R22A/D123: every service-key call, in order. The secret is recorded only so a test can assert it was passed;
   *  the component never keeps it in state or renders it. */
  setCredentialCalls: { name: string; secret: string }[] = [];
  removeCredentialCalls: string[] = [];
  /** Test helper: force a launcher failure for one service (the key text is surfaced, as the real launcher does). */
  credentialSetErrors: Record<string, string> = {};
  credentialRemoveErrors: Record<string, string> = {};
  /** R22A: every `dcc_control` service action, in order, and its mutable state. */
  serviceControlCalls: ServiceControlAction[] = [];
  /** Test helper: force one action to reject, to exercise the error path. */
  serviceControlErrors: Partial<Record<ServiceControlAction, string>> = {};
  keeperState: ServiceControlResult;
  autostartState: boolean;

  async credentialServices(): Promise<CredentialService[]> {
    return (this.data.credentialServicesInfo ?? []).map((s) => ({ ...s }));
  }

  async setCredential(name: string, secret: string): Promise<CredentialSetResult> {
    this.setCredentialCalls.push({ name, secret });
    const error = this.credentialSetErrors[name];
    if (error) throw new Error(error);
    const row = (this.data.credentialServicesInfo ?? []).find((s) => s.name === name);
    if (row) {
      row.present = true;
      row.set_utc = new Date().toISOString();
    }
    return { name, stored: true };
  }

  async removeCredential(name: string): Promise<CredentialRemoveResult> {
    this.removeCredentialCalls.push(name);
    const error = this.credentialRemoveErrors[name];
    if (error) throw new Error(error);
    const row = (this.data.credentialServicesInfo ?? []).find((s) => s.name === name);
    const removed = !!row?.present;
    if (row) {
      row.present = false;
      row.set_utc = null;
    }
    return { name, removed };
  }

  async serviceControl(action: ServiceControlAction): Promise<ServiceControlResult> {
    this.serviceControlCalls.push(action);
    const error = this.serviceControlErrors[action];
    if (error) throw new Error(error);
    switch (action) {
      case "keeper_status":
        return { ...this.keeperState };
      case "keeper_enable":
        this.keeperState = { ...this.keeperState, enabled: true, running: true };
        return { enabled: true, started: true };
      case "keeper_disable":
        this.keeperState = { ...this.keeperState, enabled: false, running: false };
        return { enabled: false, running: false };
      case "autostart_status":
        return { autostart: this.autostartState };
      case "autostart_on":
        this.autostartState = true;
        return { autostart: true };
      case "autostart_off":
        this.autostartState = false;
        return { autostart: false };
      case "api_start":
        return { message: "API starting" };
      case "api_restart":
        return { message: "API restarting" };
    }
  }
  async execution(projectId: string): Promise<ExecutionInfo> {
    const e = this.data.execution?.[projectId];
    if (!e) throw new Error("no execution info");
    return e;
  }
  async taskDiff(projectId: string, taskId: string): Promise<TaskDiff | null> {
    return this.data.diffs?.[`${projectId}:${taskId}`] ?? null;
  }
  async goals(projectId: string): Promise<GoalsInfo> {
    return this.data.goals?.[projectId] ?? { goals: [], schema: "v4" };
  }
  async goalTree(projectId: string): Promise<GoalTreeInfo | null> {
    return this.data.goalTrees?.[projectId] ?? null;
  }
  /** Keys: "<project>:<task>:<ref>:<path>" (path "" for the root). */
  async taskTree(projectId: string, taskId: string, path = "", ref: TaskRef = "branch"): Promise<TaskTree | null> {
    return this.data.trees?.[`${projectId}:${taskId}:${ref}:${path}`] ?? null;
  }
  async taskFile(projectId: string, taskId: string, path: string, ref: TaskRef = "branch"): Promise<TaskFile | null> {
    return this.data.files?.[`${projectId}:${taskId}:${ref}:${path}`] ?? null;
  }
  /** R1E: keys "<project>:<task>". Records are returned as seeded unless a test overrides `previewResults`. */
  previewCalls: { action: "start" | "stop"; projectId: string; taskId: string; name: string }[] = [];
  previewResults: Partial<Record<"start" | "stop", PreviewControlResult>> = {};
  async previews(projectId: string, taskId: string): Promise<PreviewsInfo> {
    return this.data.previews?.[`${projectId}:${taskId}`]
      ?? { configured: [], previews: [], launcher: "unbound" };
  }
  /** R13D: an old API without the route is seeded as null (the view's "not available" state). */
  async services(): Promise<ServicesInfo | null> {
    return this.data.servicesInfo ?? null;
  }
  async autonomy(): Promise<AutonomyInfo | null> {
    return this.data.autonomyInfo ?? null;
  }
  async gates(): Promise<GatesInfo | null> {
    return this.data.gatesInfo ?? null;
  }
  /** CP4: the seeded update status. Null/absent is an older API without the route. */
  async update(): Promise<UpdateInfo | null> {
    return this.data.updateInfo ?? null;
  }
  async mergeStatus(projectId: string): Promise<MergeStatus | null> { return this.data.mergeStatusInfo?.[projectId] ?? null; }
  async integrationDiff(projectId: string): Promise<IntegrationDiff | null> {
    return this.data.integrationDiffInfo?.[projectId] ?? null;
  }
  async ownerAction(action: OwnerAction, args: Record<string, unknown>, projectId?: string): Promise<OwnerActionResult> {
    (this.data.ownerActionCalls ??= []).push({ action, args, projectId });
    return this.data.ownerActionResult ?? { ok: true, message: `${action} ok` };
  }
  async gitState(projectId: string): Promise<GitState | null> { return this.data.gitStateInfo?.[projectId] ?? null; }
  async toolchain(_path: string): Promise<ToolchainInfo | null> { return this.data.toolchainInfo ?? null; }
  async liveness(projectId: string): Promise<LivenessInfo | null> { return this.data.livenessInfo?.[projectId] ?? null; }
  async claudeAccounts(): Promise<ClaudeAccountsInfo | null> { return this.data.claudeAccountsInfo ?? null; }
  async deepseekBalance(): Promise<DeepSeekBalance | null> { return this.data.deepseekBalanceInfo ?? null; }
  async morningReport(projectId: string, _sinceUtc?: string): Promise<MorningReport | null> {
    return this.data.morningReportInfo?.[projectId] ?? null;
  }
  async ownerQuestions(projectId: string): Promise<OwnerQuestions | null> {
    return this.data.ownerQuestionsInfo?.[projectId] ?? null;
  }
  async ownerActionLog(): Promise<OwnerActionLog | null> { return this.data.ownerActionLogInfo ?? null; }
  async honestStatus(projectId: string): Promise<HonestStatus | null> { return this.data.honestStatusInfo?.[projectId] ?? null; }
  async autopilotPreflight(projectId: string, runUntil?: RunUntil, hours?: number): Promise<AutopilotPreflight | null> {
    (this.data.preflightCalls ??= []).push({ projectId, runUntil, hours });
    return this.data.preflightInfo?.[projectId] ?? null;
  }
  async uploadAttachment(projectId: string, image: AttachmentUpload): Promise<{ id: string }> {
    const ups = (this.data.uploads ??= []);
    ups.push({ projectId, image });
    return { id: `${String(ups.length - 1).padStart(32, "0")}.${image.mediaType === "image/png" ? "png" : "jpg"}` };
  }
  async providerHolds(): Promise<ProviderHoldsInfo | null> {
    return this.data.providerHoldsInfo ?? null;
  }
  async alerts(): Promise<AlertsInfo | null> {
    return this.data.alertsInfo ?? null;
  }
  /** R14F: an old API without the route is seeded as null (the panel's "not available" state). */
  async activations(projectId: string): Promise<ActivationInfo | null> {
    return this.data.activationsInfo?.[projectId] ?? null;
  }
  /** CP12: every usageReport request, in order, so a test can assert the exact window it asked for. */
  usageReportCalls: { projectId: string; opts: { since?: string; until?: string; tasks?: string[] } }[] = [];
  /** CP12: the seeded report per project id; absent is an older API without the route. */
  async usageReport(projectId: string,
                    opts: { since?: string; until?: string; tasks?: string[] } = {}): Promise<UsageReport | null> {
    this.usageReportCalls.push({ projectId, opts });
    return this.data.usageReportInfo?.[projectId] ?? null;
  }
  /** R20A: every submit attempt, in order; the panel sends only the changed keys. */
  runtimeSettingCalls: { projectId: string; settings: Record<string, RuntimeSettingValue>; reason: string }[] = [];
  /** R20A: queued apply outcomes (a test pushes a refusal); an empty queue applies and updates the seeded registry. */
  runtimeSettingResults: RuntimeSettingsApplyResult[] = [];
  /** R20A: every provider policy submit attempt, in order. */
  providerPolicyCalls: { projectId: string; provider: string; entry: ProviderPolicyEntry; reason: string }[] = [];
  /** R20A: queued provider outcomes; an empty queue applies and updates the seeded report. */
  providerPolicyResults: ProviderPolicyApplyResult[] = [];
  async runtimeSettings(projectId: string): Promise<RuntimeSettingsInfo | null> {
    return this.data.runtimeSettingsInfo?.[projectId] ?? null;
  }
  async providers(): Promise<ProvidersInfo | null> {
    return this.data.providersInfo ?? null;
  }
  async setRuntimeSettings(projectId: string, settings: Record<string, RuntimeSettingValue>,
                           reason = ""): Promise<RuntimeSettingsApplyResult> {
    this.runtimeSettingCalls.push({ projectId, settings, reason });
    await this.command(projectId, "set_runtime_settings", reason ? { settings, reason } : { settings });
    const queued = this.runtimeSettingResults.shift();
    if (queued) return queued;
    const info = this.data.runtimeSettingsInfo?.[projectId] ?? null;
    const before: Record<string, unknown> = {};
    for (const key of Object.keys(settings)) before[key] = info?.settings.find((s) => s.key === key)?.value ?? null;
    if (info) {
      const settingsList = info.settings.map((s) => Object.prototype.hasOwnProperty.call(settings, s.key)
        ? { ...s, value: settings[s.key] } : s);
      this.data.runtimeSettingsInfo![projectId] = { ...info, settings: settingsList };
    }
    return { outcome: "applied", before, after: { ...settings },
             applies: info?.applies ?? "next supervisor tick (no restart)" };
  }
  async setProviderPolicy(projectId: string, provider: string, entry: ProviderPolicyEntry,
                          reason = ""): Promise<ProviderPolicyApplyResult> {
    this.providerPolicyCalls.push({ projectId, provider, entry, reason });
    await this.command(projectId, "set_provider_policy", reason ? { provider, entry, reason } : { provider, entry });
    const queued = this.providerPolicyResults.shift();
    if (queued) return queued;
    const info = this.data.providersInfo ?? null;
    const row = info?.providers.find((p) => p.provider === provider);
    const before = row?.mode ?? "legacy";
    if (info) {
      const updated = {
        provider, mode: entry.mode, configured_mode: entry.mode, mechanism: entry.mechanism,
        budgets: entry.budgets ?? {}, models: row?.models ?? [], problems: [], changed_utc: new Date().toISOString(),
      };
      this.data.providersInfo = {
        ...info,
        providers: [...info.providers.filter((p) => p.provider !== provider), updated]
          .sort((a, b) => a.provider.localeCompare(b.provider)),
      };
    }
    return { outcome: "applied", provider, before, after: entry.mode,
             note: "budgets are estimates; provider billing is authoritative" };
  }
  /** R14B: every create attempt, in order; tests assert the exact task and label. */
  checkpointCalls: { projectId: string; taskId: string; label: string }[] = [];
  /** R14B: queued POST outcomes (a test pushes a refusal); an empty queue creates and appends a record. */
  checkpointResults: CheckpointCreateResult[] = [];
  async checkpoints(projectId: string, taskId: string): Promise<CheckpointsInfo | null> {
    return this.data.checkpointsInfo?.[`${projectId}:${taskId}`] ?? null;
  }
  async createCheckpoint(projectId: string, taskId: string, label: string): Promise<CheckpointCreateResult> {
    this.checkpointCalls.push({ projectId, taskId, label });
    const queued = this.checkpointResults.shift();
    if (queued) return queued;
    const key = `${projectId}:${taskId}`;
    const info = this.data.checkpointsInfo?.[key] ?? null;
    const support = info?.support ?? { kilo: "supported" };
    const harness = Object.keys(support)[0] ?? "kilo";
    const checkpoint_id = `CKPT-test-${String(this.checkpointCalls.length).padStart(3, "0")}`;
    const record: CheckpointRecord = {
      checkpoint_id, task_id: taskId, harness, session_id: null, state: "valid",
      label: label.trim() || null, created_utc: new Date().toISOString(),
      git: { head: "test-head", branch: "test-branch" },
      transcript: { support: support[harness] ?? "supported", kind: "kilo-sqlite" },
    };
    // A fresh object, not an in-place unshift: the panel's reload must see a new reference to re-render.
    (this.data.checkpointsInfo ??= {})[key] = {
      checkpoints: [record, ...(info?.checkpoints ?? [])],
      support,
    };
    return { outcome: "created", checkpoint_id };
  }
  async previewStart(projectId: string, taskId: string, name: string): Promise<PreviewControlResult> {
    this.previewCalls.push({ action: "start", projectId, taskId, name });
    return this.previewResults.start ?? { outcome: "started" };
  }
  async previewStop(projectId: string, taskId: string, name: string): Promise<PreviewControlResult> {
    this.previewCalls.push({ action: "stop", projectId, taskId, name });
    return this.previewResults.stop ?? { outcome: "stopped" };
  }
  async visualCaptures(projectId: string): Promise<VisualCapture[]> {
    return this.data.visual?.[projectId] ?? [];
  }
  /** Images are keyed "<project>:<file>" where file is "<capture>.png" or an annotated "<capture>.fbN.png". */
  async visualImage(projectId: string, captureId: string, file?: string): Promise<VisualImage | null> {
    return this.data.images?.[`${projectId}:${file ?? `${captureId}.png`}`] ?? null;
  }
  projectCalls: { action: ProjectAction; args: Record<string, string> }[] = [];
  projectResults: Partial<Record<ProjectAction, string>> = {};
  async project(action: ProjectAction, args: Record<string, string>) {
    this.projectCalls.push({ action, args });
    return this.projectResults[action] ?? "{}";
  }
  async commandStatus(_p: string, cid: string) { return (this.data.commands ?? []).find((c) => c.command_id === cid) ?? null; }
  async commands() { return this.data.commands ?? []; }
  async conversation(projectId: string, after: number) {
    const c = this.data.conversation?.[projectId] ?? { items: [], next_after: 0, messages: [] };
    const items = c.items.filter((i) => i.seq > after);
    return { items, next_after: items.length ? items[items.length - 1].seq : after, messages: c.messages };
  }

  /** R25A/D134: slice the seeded history the way `before=` does, so the view's latest-first loading is exercised. */
  async conversationLatest(projectId: string, limit = 500): Promise<ConversationPage> {
    return this.conversationBefore(projectId, Number.MAX_SAFE_INTEGER, limit);
  }

  async conversationBefore(projectId: string, firstSeq: number, limit = 500): Promise<ConversationPage> {
    const c = this.data.conversation?.[projectId] ?? { items: [], next_after: 0, messages: [] };
    const older = c.items.filter((i) => i.seq < firstSeq);
    const items = older.slice(Math.max(0, older.length - limit));
    return {
      items,
      next_after: items.length ? items[items.length - 1].seq : firstSeq,
      messages: c.messages,
      earlier: older.length > items.length,
      first_seq: items.length ? items[0].seq : null,
    };
  }

  private listeners: { projectId: string; after: number; onEvent: (e: DccEvent) => void }[] = [];

  async projects() { return this.data.projects; }
  async snapshot(projectId: string) {
    const s = this.data.snapshots[projectId];
    if (!s) throw new Error("unknown project");
    return s;
  }
  async events(projectId: string, after: number, limit = 500, taskId?: string, runId?: string) {
    const evs = (this.data.events[projectId] ?? [])
      .filter((e) => e.seq > after && (!taskId || e.task_id === taskId) && (!runId || e.run_id === runId)).slice(0, limit);
    return { events: evs, next_after: evs.length ? evs[evs.length - 1].seq : after };
  }
  async content(projectId: string, seq: number) {
    return this.data.content?.[`${projectId}:${seq}`] ?? null;
  }
  subscribe(projectId: string, after: number, onEvent: (e: DccEvent) => void, onStatus: (s: StreamStatus) => void) {
    const l = { projectId, after, onEvent };
    this.listeners.push(l);
    onStatus({ state: "live", lastSeq: after });
    return () => { this.listeners = this.listeners.filter((x) => x !== l); };
  }
  /** Test helper: deliver a new event to subscribers. */
  push(e: DccEvent) {
    (this.data.events[e.project_id] ??= []).push(e);
    for (const l of this.listeners) if (l.projectId === e.project_id && e.seq > l.after) l.onEvent(e);
  }
}
