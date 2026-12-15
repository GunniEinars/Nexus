// DCC local API v1 types (mirror of src/command_center/api.py; DECISIONS D23). Read-only.
// Every string that originates from a model, tool or repository is untrusted display data:
// render it as text, never as HTML, and never act on it.

export interface SupervisorInfo {
  running: boolean;
  pid: number | null;
  last_tick: string | null;
  paused: boolean;
  stop_requested: boolean;
  runtime: string | null;
}

export interface ProjectSummary {
  id: string;
  name: string | null;
  repo: string | null;
  base_branch: string | null;
  supervisor: SupervisorInfo;
  event_store: boolean;
  head_seq: number | null;
}

export interface TaskView {
  id: string;
  state: string;
  attempts: number;
  branch: string | null;
  base: string | null;
  worktree: string | null;
  depends_on: string[];
  priority: number;
  model: string | null;
  session_id: string | null;
  started: string | null;
  write_scope: string[] | null;
}

export interface RunView {
  run_id: string;
  task_id: string | null;
  attempt: number | null;
  role: string | null;
  provider: string | null;
  model: string | null;
  session_id: string | null;
  started_utc: string | null;
  ended_utc: string | null;
  exit_code: number | null;
  last_seq: number;
}

export interface Lease {
  holder: string;
  pid: number;
  mode: string;
  acquired: string;
}

export interface Snapshot {
  api_version: number;
  project_id: string;
  generated_at_utc: string;
  supervisor: SupervisorInfo;
  tasks: TaskView[];
  tasks_source: string;
  runs: RunView[];
  head_seq: number | null;
  drift: string[] | null;
  lease: Lease | null;
  /** Reason text when principal activations are halted after an auth-route mismatch (D25); null otherwise. */
  auth_hold: string | null;
  /**
   * Which runtime this API process serves versus the promoted one (T7B). Optional and nullable: an older API
   * omits it entirely, and a dev checkout has no ids. `stale` is true only when both ids are known and differ.
   */
  api_runtime?: { serving: string | null; promoted: string | null; stale: boolean } | null;
  configured: { worker_model: string | null; architect_model: string | null; max_workers: number | null;
                auto_architect: boolean | null; local_max_workers?: number | null; source: string };
}

export type Provenance = "provider_reported" | "supervisor_measured" | "principal_verified" | "owner_stated";

export interface DccEvent {
  seq: number;
  event_id: string;
  kind: string;
  observed_at_utc: string;
  recorded_at_utc: string;
  project_id: string;
  mission_id: string | null;
  task_id: string | null;
  attempt: number | null;
  run_id: string | null;
  source: string;
  actor_role: string;
  actor_id: string | null;
  provider: string | null;
  model: string | null;
  session_id: string | null;
  provenance: Provenance;
  visibility: "project_local" | "transcript";
  payload: Record<string, unknown>;
  raw_ref: { log: string; line: number } | null;
  has_content: boolean;
}

export interface EventPage {
  events: DccEvent[];
  next_after: number;
}

export interface EventContent {
  seq: number;
  kind: string;
  text: string;
  trust: "untrusted";
}

// ---- Task diff (D41). Everything here is untrusted display data; the patch is a unified diff cut at 400 kB.
// ---------------------------------------------------------------- this host: connections (D59, UN6)
export interface HostToolCandidate {
  path: string;
  auto_select: boolean;       // false = a script shim, reported only (never launched automatically)
  note?: string;
  version?: string | null;    // first meaningful line of `--version`; null when it could not be read
}

export interface HostTool {
  role: "harness" | "local_runtime" | "tool";
  found: HostToolCandidate[];
  selected: string | null;    // the executable NEXUS would use; null = not found (or shims only)
  harness?: string;           // adapter id for harnesses (claude-code, kilo, codex, ...)
  adapter_manifest?: boolean; // false = NEXUS cannot drive this harness yet
  endpoint?: string;          // loopback endpoint probed for local runtimes
  service?: { reachable: boolean; status?: number; version?: string; models_listed?: number; error?: string };
}

/** A model a local runtime has on this computer (D64: discovered, never a hardcoded list). */
export interface LocalModel {
  runtime: "lmstudio" | "ollama" | string;
  model: string;
  worker_model: string;          // the id for Team Builder / set_model, e.g. "lmstudio/<key>" or "ollama/<name>"
  display: string;
  params: string | null;
  architecture: string | null;
  quantization: string | null;
  size_bytes: number | null;
  vision: boolean;
  tool_use: boolean;             // trained/templated for tool calling (a capability, not a qualification)
  max_context: number | null;
  loaded: boolean;
  memory_estimate_gb: number | null;   // an estimate (weights + KV allowance), never a measurement
  fits_now: boolean | null;
  qualification: { status: "qualified" | "not_qualified" | "untested"; evidence?: string; recorded_utc?: string;
                   details?: Record<string, unknown> };
  facts_source: string;
}

export interface HostProfile {
  host_id: string;
  name: string | null;
  discovered_utc: string;
  python: string;
  data_root: string;
  hardware: { os: string; machine: string; logical_cpus: number | null; ram_gb?: number; ram_available_gb?: number;
              gpus?: { name: string; adapter_ram_gb: number | null }[] | null; gpu_note?: string };
  tools: Record<string, HostTool>;
  local_models?: LocalModel[];
  notes: string[];
}

export interface HostInfo {
  identity: { host_id: string; name: string | null; created_utc: string;
              resources: { max_parallel_workers: number | null;
                           local_inference: { max_ram_gb: number | null; max_vram_gb: number | null; allowed: boolean } } } | null;
  profile: HostProfile | null;   // the last `dcc host discover`; may be stale (see discovered_utc)
  stale_hint: string;
}

// ---------------------------------------------------------------- persistent goals (D53, G4)
export type GoalLevel = "project" | "mission" | "worker" | "task";
export type GoalState = "active" | "paused" | "blocked" | "complete" | "cancelled";
export type CriterionKind = "task_merged" | "verify_command" | "artifact" | "owner_review";
export type CriterionState = "pending" | "satisfied" | "failed" | "stale";

/** Criterion specs as goal_create accepts them (commands._validate_criteria). */
export type CriterionSpec =
  | { kind: "task_merged"; spec: { task: string } }
  | { kind: "verify_command"; spec: { name: string } }          // a name from the OWNER's goal_verifications allow-list
  | { kind: "artifact"; spec: { path: string; sha256?: string } }  // relative path committed on the base branch
  | { kind: "owner_review"; spec: { question: string } };

export interface GoalCriterion {
  criterion_id: string;
  goal_id: string;
  kind: CriterionKind;
  spec: Record<string, unknown>;
  state: CriterionState;
  /** Supervisor-measured evidence (never an agent claim). verify_command output_tail is UNTRUSTED text. */
  evidence: Record<string, unknown> | null;
  evaluated_utc: string | null;
}

export interface Goal {
  goal_id: string;
  parent_id: string | null;
  level: GoalLevel;
  title: string;
  outcome: string;
  state: GoalState;
  priority: number;
  responsible: string;
  spec: Record<string, unknown>;
  limits: Record<string, unknown>;
  created_by: string;
  created_utc: string;
  updated_utc: string;
  completed_utc: string | null;
  blocked_reason: string | null;
  version: number;              // goal_edit needs the current version (optimistic concurrency)
  criteria: GoalCriterion[];
  depends_on: string[];
}

export interface GoalsInfo {
  goals: Goal[];
  schema: "v4" | "pre-v4";      // pre-v4: the project's store predates goals (no goals possible yet)
}

/** R1B: one criterion as the bounded goal tree reports it (a label plus its state, never the evidence body). */
export interface GoalTreeCriterion {
  criterion_id: string;
  name: string;                 // UNTRUSTED derived label (e.g. an owner question); render as text only
  state: CriterionState;
}

export interface GoalTreeCriteria {
  total: number;
  met: number;                  // criteria whose state is "satisfied"
  items: GoalTreeCriterion[];
}

/** R1B: one node of `GET /v1/projects/{id}/goals/tree`. Title and blocked_reason are untrusted text. */
export interface GoalTreeNode {
  goal_id: string;
  title: string;
  level: GoalLevel;
  state: GoalState;
  parent_id: string | null;
  criteria: GoalTreeCriteria;
  depends_on: string[];
  blocked_reason: string | null;
  children: GoalTreeNode[];
}

/** The server-built goal hierarchy. Bounded server-side: at most 500 goals, nesting at most 6 levels. */
export interface GoalTreeInfo {
  tree: GoalTreeNode[];
  count: number;                // nodes present in the returned tree
  truncated: boolean;           // more goals exist, or nesting was cut at the depth bound
  schema: "v4" | "pre-v4";
}

// ---------------------------------------------------------------- visual feedback (W3, D58)
/** Annotation geometry is normalized to the image: 0..1 fractions of width/height, origin top-left. */
export type VisualAnnotation =
  | { kind: "box"; x: number; y: number; w: number; h: number; text?: string }
  | { kind: "arrow"; x: number; y: number; x2: number; y2: number; text?: string }
  | { kind: "note"; x: number; y: number; text?: string };

export interface VisualFeedbackRecord {
  n: number;
  annotated: string;          // file name of the rendered annotated PNG (fetch with Bridge.visualImage)
  sha256: string;
  message_id: string;         // the owner message delivered to the principal
  annotations: VisualAnnotation[];
  note: string | null;
  task: string | null;
  compare_to: string | null;
  command_id: string;
  created_utc: string;
}

export interface VisualCapture {
  capture_id: string;         // V-YYYYMMDDTHHMMSS-xxxx
  created_utc: string;
  source: "native_capture" | string;
  project?: string;
  package?: string | null;    // the native-lane package that launched the instance (often a task id)
  instance_pid?: number | null;
  task?: string | null;
  source_revision?: string | null;  // null = unknown (not attributable); never guessed
  window_title?: string;      // UNTRUSTED text from the captured application: render as text only
  label?: string | null;
  width: number;
  height: number;
  sha256: string;
  bytes: number;
  feedback: VisualFeedbackRecord[];
  review: { decision: "accept" | "reject"; note: string | null; at: string; command_id: string } | null;
}

export interface VisualImage {
  capture_id: string;
  file: string;
  width: number;
  height: number;
  data_url: string;           // data:image/png;base64,... (CSP allows img-src data:)
}

// ---------------------------------------------------------------- remote mobile devices (G6h, D84)
/** A phone that redeemed a pairing link and waits for the owner to confirm its device-bound code (D84).
 *  Every string is untrusted display data: render as text, never HTML. */
export interface PendingDevice {
  device_id: string;                 // dev-<10 hex>
  name: string | null;
  projects: string[] | null;
  redeemed_utc: string | null;
  confirmation_code: string;         // 6 digits, bound to this device
}

/** The outcome of a confirm attempt. `confirmed` carries the device that left the pending list; every other
 *  outcome carries the error text (already bounded) for display. The call never rejects. */
export type RemoteConfirmResult =
  | { outcome: "confirmed"; device_id: string }
  | { outcome: "mismatch" | "invalid" | "rate_limited" | "failed"; detail: string };

// ---------------------------------------------------------------- file / worktree inspection (WS5, D70)
export type TaskRef = "branch" | "base";
export interface TaskTreeEntry { name: string; path: string; type: "dir" | "file"; size: number | null; }
export interface TaskTree {
  task: string; ref: TaskRef; ref_name: string; path: string;
  entries: TaskTreeEntry[]; truncated: boolean;
  note: string;                 // committed content of the branch; uncommitted worktree changes are not shown
}
export interface TaskFile {
  task: string; ref: TaskRef; ref_name: string; path: string; size: number;
  binary: boolean;
  text: string | null;          // UNTRUSTED repository content: render as plain text only; null when binary
  truncated: boolean;           // over 256 KiB
  trust: "untrusted";
}

export interface TaskDiff {
  task: string;
  base: string;
  branch: string;
  files: { path: string; additions: number | null; deletions: number | null }[];
  commits: { sha: string; subject: string }[];
  patch: string;
  truncated: boolean;
  trust: "untrusted";
  /** D55: set when the branch is already integrated; the diff then shows what that merge commit brought in. */
  integrated?: { merge: string; subject: string } | null;
}

// ---------------------------------------------------------------- per-task previews (WS4, D81)
/** Lifecycle states the preview manager records. An unknown future string is rendered as text, never assumed live. */
export type PreviewState = "starting" | "ready" | "timeout" | "exited" | "failed" | "stopped";
/** One preview status record. `url` is loopback (`http://127.0.0.1:<port>/`) and only set while live. */
export interface PreviewStatus {
  task_id: string;
  name: string;
  state: PreviewState | string;
  port: number;
  url: string | null;
  pid: number | null;
  started_at: string;
  ready_at: string | null;
  ended_at: string | null;
  detail: string;
}

/** `GET /v1/projects/{id}/tasks/{task}/previews`. `error` is set when the owner's previews config is invalid. */
export interface PreviewsInfo {
  configured: string[];
  previews: PreviewStatus[];
  launcher: "bound" | "unbound";
  error?: string;
}

/** The typed outcome of a start/stop request; the bridge resolves with one of these and never throws. */
export type PreviewControlOutcome = "started" | "stopped" | "unconfigured" | "conflict" | "not_found" | "rate_limited" | "failed";
export interface PreviewControlResult {
  outcome: PreviewControlOutcome;
  /** The record the API returned on success (state "ready"/"stopped"), when it returned a body. */
  preview?: PreviewStatus;
  /** Bounded error text for display on any non-success outcome. */
  detail?: string;
}

// ---- Owner commands (D35, D36). "accepted" means stored in the inbox, never "executed".
export type CommandKind =
  | "pause" | "resume" | "drain" | "stop" | "emergency_stop" | "set_priority" | "set_task_state"
  | "cancel_task" | "cancel_principal" | "owner_message" | "approve" | "new_principal_session" | "set_execution"
  | "visual_capture" | "visual_feedback" | "visual_review"
  | "goal_create" | "goal_pause" | "goal_resume" | "goal_cancel" | "goal_edit" | "goal_review"
  | "set_model" | "set_capacity" | "set_activation_allowance" | "checkpoint_create" | "set_runtime_settings"
  | "set_provider_policy" | "resume_principal" | "dismiss_alert"
  | "autopilot_start" | "autopilot_end" | "set_work_profile" | "report_problem";

/** owner_message modes: chat (`message`), plan only, no dispatch (`plan`, D60), plan and execute (`mission`). */
export type OwnerMessageMode = "message" | "plan" | "mission";
export type CommandState = "accepted" | "executing" | "succeeded" | "failed" | "rejected";

export interface CommandRecord {
  command_id: string;
  kind: CommandKind;
  args: Record<string, unknown>;
  issued_by: string;
  issued_at_utc: string;
  state: CommandState;
  result: Record<string, unknown> | null;
  updated_at_utc: string;
}

export interface CommandReceipt {
  command_id: string;
  state: CommandState;
  duplicate: boolean;
  supervisor_running: boolean;
  note: string;
}

// ---- Conversation (owner messages + principal activity). Text is untrusted display data.
export interface ConversationItem extends Omit<DccEvent, "has_content" | "raw_ref"> {
  content: string | null;
  trust: "untrusted" | null;
}

export interface OwnerMessage {
  message_id: string;
  created_utc: string;
  path: string | null;
  state: "queued" | "delivered" | "answered" | "failed";
  command_id: string | null;
  activation: string | null;
  session_id: string | null;
}

export interface ConversationPage {
  items: ConversationItem[];
  next_after: number;
  messages: OwnerMessage[];
  /** R25A/D134: a `before=` page says whether items older than `first_seq` exist. An `after=` page omits it. */
  earlier?: boolean;
  /** R25A/D134: the oldest sequence on a `before=` page: the cursor for the next older page (`null` when empty). */
  first_seq?: number | null;
}

// ---------------------------------------------------------------- service keys (R22A, D123)
/** One service that takes an owner-entered key (`credstore.SERVICES`). Names, labels, times and the create URL
 *  only; the stored ciphertext and the key itself never leave the launcher. */
export interface CredentialService {
  name: string;                 // credential name accepted by `dcc credentials set` (e.g. "deepseek")
  label: string;                // display label
  used_by: string;              // what NEXUS uses the key for (untrusted display text only)
  env: string | null;           // worker environment variable the key is injected into for its route, if any
  url: string;                  // where the owner creates the key
  present: boolean;             // a key is stored for this service
  set_utc: string | null;       // when the stored key was saved; null when absent
}

/** `credential_services()`: every known service with whether a key is stored. */
export interface CredentialServicesInfo {
  services: CredentialService[];
}

/** `credential_set({name, secret})`: the launcher stored the key (it is never echoed back). */
export interface CredentialSetResult {
  name: string;
  stored: boolean;
}

/** `credential_remove({name})`: whether a stored key was removed. */
export interface CredentialRemoveResult {
  name: string;
  removed: boolean;
}

// ---------------------------------------------------------------- NEXUS service control (R22A, D123)
/** The `dcc_control` service actions the Settings panel uses, plus the local API lifecycle it also exposes.
 *  These sit beside the existing `supervisor_*`, `api_start`, `api_restart` and `host_discover` actions. */
export type ServiceControlAction =
  | "keeper_enable" | "keeper_disable" | "keeper_status"
  | "autostart_on" | "autostart_off" | "autostart_status"
  | "api_start" | "api_restart";

/** The parsed `dcc_control` answer. The launcher prints JSON for the keeper and sign-in actions (fields depend on
 *  the action); `api_start`/`api_restart` print a plain sentence, which the bridge carries in `message`. */
export interface ServiceControlResult {
  // keeper_status / keeper_enable / keeper_disable
  enabled?: boolean;
  running?: boolean;
  started?: boolean;
  utc?: string | null;
  pid?: number | null;
  services?: Record<string, string>;
  // autostart_status / autostart_on / autostart_off
  autostart?: boolean;
  shortcut?: string;
  program?: string;
  arguments?: string;
  keeper_enabled?: boolean;
  keeper_running?: boolean;
  // plain-text answer from api_start / api_restart
  message?: string;
}

// ---------------------------------------------------------------- service health (R13D, CONSOL §6/§33)
/** One service's recovery state, as the keeper reports it. An unknown future string is never treated as "ok". */
export type ServiceState = "ok" | "wait" | "restart" | "blocked";

/** The keeper's own state plus the state of every service it watches (`GET /v1/services`). */
export interface KeeperInfo {
  enabled: boolean;
  running: boolean;
  utc: string | null;             // last health check; null = never checked
  services: Record<string, ServiceState>;
}

/** The interpreter NEXUS services run on (D99). `selected` says whether it is the dedicated one. */
export interface ServicePythonInfo {
  path: string;
  selected: "dedicated" | "current";
}

/** The read-only service health payload. A missing route (older API) resolves to null in the bridge. */
export interface ServicesInfo {
  keeper: KeeperInfo;
  python: ServicePythonInfo;
}

// ---------------------------------------------------------------- conversation checkpoints (R14B, D90)
/** How well a harness can anchor a checkpoint. An unknown future string is never treated as "supported". */
export type CheckpointSupport = "supported" | "partial" | "unsupported";

export interface CheckpointGit {
  head: string | null;
  branch: string | null;
}

/** Transcript metadata only: the panel never receives or renders transcript content. */
export interface CheckpointTranscript {
  support: CheckpointSupport | string | null;
  kind: string | null;
}

/** One checkpoint row from `GET /v1/projects/{id}/checkpoints?task=<tid>`. Every string is untrusted text. */
export interface CheckpointRecord {
  checkpoint_id: string;
  task_id: string | null;
  harness: string;
  session_id: string | null;
  state: string;                 // valid | degraded | superseded | archived (unknown is rendered as text)
  label: string | null;
  created_utc: string;
  git: CheckpointGit | null;
  transcript: CheckpointTranscript | null;
}

/** The task's checkpoints (newest first as served) plus each harness's support level. */
export interface CheckpointsInfo {
  checkpoints: CheckpointRecord[];
  support: Record<string, CheckpointSupport | string>;
}

/** The typed outcome of a create request. The bridge resolves with one of these and never throws; an older API
 *  without the route is `unavailable`, and a `checkpoints.py` refusal keeps its stable code. */
export type CheckpointCreateResult =
  | { outcome: "created"; checkpoint_id: string }
  | { outcome: "refused"; code: string; message: string }
  | { outcome: "unavailable"; message: string }
  | { outcome: "failed"; message: string };

// ---------------------------------------------------------------- principal activation allowance (R14F, D106)
/** The effective allowance for the local date (`allowance.effective`). `temporary` is true only while a `today`
 *  limit set through `set_activation_allowance` applies; it then expires by itself at local midnight. */
export interface ActivationAllowance {
  date: string;
  limit: number;
  default: number;
  temporary: boolean;
  reason: string;
}

/** One activation from the content-free history: when, how many trigger events, and those events' kinds. */
export interface ActivationHistoryEntry {
  time: string | null;
  events: number;
  reasons: string[];
}

/**
 * R14F: `GET /v1/projects/{id}/activations`. Content-free: times, counts, event kinds and flags. An older API
 * without the route resolves to null in the bridge.
 *
 * `remote` is optional and set only by the mobile gateway: it reports whether the caller may submit
 * `set_activation_allowance` remotely. The local desktop API omits it. Absence means "not allowed remotely", so a
 * mobile client never assumes a permission the server did not grant.
 */
export interface ActivationInfo {
  allowance: ActivationAllowance;
  consumed: number;
  remaining: number;
  reset: string;
  timezone: string;
  utc_offset: string;
  paused: boolean;
  breaker_open: boolean;
  network_wait: boolean;
  history: ActivationHistoryEntry[];
  remote?: { can_set_allowance?: boolean };
}

// ---- Execution profiles (D46, D50). Options are exact harness tokens from capability manifests.
export interface ExecutionAppliedRecord {
  control: string;
  requested: string | null;
  requested_from: string | null;
  applied: { value: string | null; via: string | null; state: "applied" | "not_set"; meaning?: string };
  confirmed: { value: string | null; state: string; evidence?: string | null };
  warning?: string;
  provider_effective_documented?: string;
  out_of_band?: { env: string; value: string; note: string };
}

export interface ExecutionRole {
  harness: string | null;
  harness_version_tested: string | null;
  model_configured: string | null;
  reasoning_effort: {
    options: string[];
    model_default: string | null;
    warnings: Record<string, string>;
    current: { value: string; level: string; origin: string } | null;
    scope: string | null;
    change_in_session: string | null;
    confirmation: string;
  };
  last_applied: ExecutionAppliedRecord[] | null;
}

export interface ExecutionInfo {
  project_id: string;
  roles: { principal: ExecutionRole; worker: ExecutionRole };
  note: string;
}

// ---------------------------------------------------------------- owner runtime settings (R20A, D117)
/** The control type of one registry entry (`runtime_settings.REGISTRY`). */
export type RuntimeSettingType = "int" | "float" | "bool" | "int_list" | "host_map";
/** A setting's JSON value. `int_list` is number[], `host_map` is provider -> host:port, `bool` is boolean. */
export type RuntimeSettingValue = number | boolean | number[] | Record<string, string> | null;

/**
 * One entry of `GET /v1/projects/{id}/settings` (`runtime_settings.effective`): the registry spec with the
 * effective value and the registry default. `min`/`max` bound `int`, `float` and each `int_list` element; `max_len`
 * bounds `int_list` and `host_map`. The app renders the controls from this data and never hard-codes the list.
 */
export interface RuntimeSettingEntry {
  key: string;
  group: string;
  type: RuntimeSettingType;
  label: string;
  value: RuntimeSettingValue;
  default: RuntimeSettingValue;
  min?: number;
  max?: number;
  max_len?: number;
}

export interface RuntimeSettingsInfo {
  settings: RuntimeSettingEntry[];
  /** Registry groups in display order (`recovery`, `autonomy`, `resources`). */
  groups: string[];
  applies: string;
}

/** The typed outcome of `set_runtime_settings`, resolved by the bridge and never rejected. */
export type RuntimeSettingsApplyResult =
  | { outcome: "applied"; before: Record<string, unknown>; after: Record<string, unknown>; applies: string }
  | { outcome: "rejected" | "failed"; message: string };

// ---------------------------------------------------------------- provider usage policy (R20A, D113)
/** A usage mode (`provider_policy.MODES`); `legacy` means the provider has no policy entry. */
export type ProviderMode = "disabled" | "free_only" | "paid_uncapped" | "paid_capped" | "legacy";
/** How a provider actually charges (`provider_policy.MECHANISMS`). */
export type ProviderMechanism = "free_tier" | "prepaid" | "pay_as_you_go" | "subscription" | "local";

/** Owner budgets are estimates only; provider billing is authoritative. Amounts are positive numbers. */
export interface ProviderBudgets {
  per_task?: number;
  daily?: number;
  monthly?: number;
}

/** One row of `GET /v1/providers` (`Backend.providers`). Models are names only; the payload never carries keys. */
export interface ProviderPolicyRow {
  provider: string;
  /** The mode in force now (`provider_policy.effective_mode`); `legacy` when there is no policy entry. */
  mode: ProviderMode;
  /** The stored mode from the entry, or null when the row has no configured mode. */
  configured_mode: ProviderMode | null;
  mechanism: ProviderMechanism | null;
  budgets: ProviderBudgets;
  models: string[];
  problems: string[];
  changed_utc?: string | null;
}

export interface ProvidersInfo {
  providers: ProviderPolicyRow[];
  /** The report's own sentence about providers without an entry (existing behaviour is unchanged). */
  legacy: string;
  modes: ProviderMode[];
  mechanisms: ProviderMechanism[];
}

/** The editable fields of `set_provider_policy` (never keys or tokens: credentials stay in `dcc credentials`). */
export interface ProviderPolicyEntry {
  mode: ProviderMode;
  mechanism: ProviderMechanism;
  budgets?: ProviderBudgets;
  free_allowance_confirmed?: boolean;
}

/** The typed outcome of `set_provider_policy`, resolved by the bridge and never rejected. */
export type ProviderPolicyApplyResult =
  | { outcome: "applied"; provider: string; before: string; after: string; note: string }
  | { outcome: "rejected" | "failed"; message: string };
