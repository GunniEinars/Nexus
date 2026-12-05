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
  configured: { worker_model: string | null; architect_model: string | null; max_workers: number | null;
                auto_architect: boolean | null; source: string };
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

// ---- Owner commands (D35, D36). "accepted" means stored in the inbox, never "executed".
export type CommandKind =
  | "pause" | "resume" | "drain" | "stop" | "emergency_stop" | "set_priority" | "set_task_state"
  | "cancel_task" | "cancel_principal" | "owner_message" | "approve" | "new_principal_session" | "set_execution"
  | "visual_capture" | "visual_feedback" | "visual_review";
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
