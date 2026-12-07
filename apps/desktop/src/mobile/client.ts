// NEXUS Mobile signed client (mission R2, task R2-A). The server contract is src/command_center/gateway.py — read
// it together with this file. WebCrypto only; no Node/browser-specific crypto library and no extra dependency.
//
// Every request except pairing carries X-Nexus-Device, X-Nexus-Timestamp, X-Nexus-Nonce and X-Nexus-Signature. The
// signature covers exactly the path+query that is sent and exactly the bytes put on the wire, so the body is
// serialised once to bytes and those same bytes are both hashed and sent.

import type { Snapshot } from "../api/types";
import { importDeviceKey, type Credential, type CredentialStore } from "./storage";

const encoder = new TextEncoder();
const HMAC: HmacImportParams = { name: "HMAC", hash: "SHA-256" };
const COMMAND_ID_RE = /^[A-Za-z0-9-]{8,80}$/;
const MAX_ATTEMPTS = 3; // initial try + up to two retries after a network error
const NONCE_BYTES = 24; // 24 bytes -> 32 base64url characters (server accepts 16..64)

export type MobileErrorKind =
  | "unauthorized"
  | "needs_repair"
  | "forbidden"
  | "confirmation_required"
  | "disabled"
  | "http"
  | "network"
  | "host_mismatch"
  | "host_changed"
  | "rate_limited"
  | "clock";

/** G7/T6B: the exact owner-facing text for a device the workstation no longer accepts. */
export const NEEDS_REPAIR_MESSAGE = "This device is no longer accepted by the workstation — pair again";

/**
 * The persisted credential object, with the G7 flag stored next to it (same record, same store). A credential stored
 * before this flag existed simply has no property, which reads as `needsRepair: false`; nothing else about the stored
 * shape changes.
 */
type StoredCredential = Credential & { needsRepair?: boolean };

export interface MobileErrorOptions {
  status?: number;
  /** Set for `unauthorized`: true means the device is still pending on the workstation, false means revoked. */
  pending?: boolean;
}

/** Typed failure the screens can switch on without parsing messages. */
export class MobileError extends Error {
  readonly kind: MobileErrorKind;
  readonly status?: number;
  readonly pending?: boolean;
  /** Only for `host_changed`: stores the verified new pairing, replacing the old host. Call only on the owner's
   *  explicit choice ("forget the old host"). */
  accept?: () => Promise<PairResult>;

  constructor(kind: MobileErrorKind, message: string, options: MobileErrorOptions = {}) {
    super(message);
    this.name = "MobileError";
    this.kind = kind;
    this.status = options.status;
    this.pending = options.pending;
  }
}

/** The 202 receipt from the command inbox. `state` is the inbox state, never proof of execution (D35/D52). */
export interface CommandReceipt {
  command_id: string;
  state: string;
  duplicate?: boolean;
  supervisor_running?: boolean;
  note?: string;
  [key: string]: unknown;
}

/**
 * The snapshot slice the mobile Team screen reads (R15B). Values are configured, not observed: the snapshot's own
 * `source` says so and the screen never presents them as effective evidence (D29).
 *
 * `authorized_worker_models` is the snapshot's list of worker models the owner may choose without a new billing
 * authorization (the set_model provider gate). An older API omits it; the screen then offers only the configured
 * worker model and says so, rather than inventing choices.
 */
export interface TeamSnapshotView {
  principal_model: string | null;
  worker_model: string | null;
  max_workers: number | null;
  local_max_workers: number | null;
  authorized_worker_models: string[];
  source: string;
}

function stringOrNull(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
}

function intOrNull(value: unknown): number | null {
  return typeof value === "number" && Number.isInteger(value) ? value : null;
}

function stringList(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  const out: string[] = [];
  for (const item of value) {
    const text = stringOrNull(item);
    if (text !== null && !out.includes(text)) out.push(text);
  }
  return out;
}

/**
 * Normalise the project snapshot for the Team screen. The configured worker model is always an authorized choice
 * (the project is configured with it today); any other entries come only from the snapshot. Malformed entries are
 * dropped instead of being rendered or submitted.
 */
export function teamSnapshotView(snapshot: Snapshot): TeamSnapshotView {
  const configured = (snapshot.configured ?? {}) as unknown as Record<string, unknown>;
  const root = snapshot as unknown as Record<string, unknown>;
  const worker = stringOrNull(configured.worker_model);
  const authorized = [
    ...stringList(configured.authorized_worker_models),
    ...stringList(configured.allowed_worker_models),
    ...stringList(configured.worker_models),
    ...stringList(configured.authorized_models),
    ...stringList(root.authorized_worker_models),
  ];
  const choices = worker !== null && !authorized.includes(worker) ? [worker, ...authorized] : authorized;
  return {
    principal_model: stringOrNull(configured.architect_model),
    worker_model: worker,
    max_workers: intOrNull(configured.max_workers),
    local_max_workers: intOrNull(configured.local_max_workers),
    authorized_worker_models: [...new Set(choices)],
    source: stringOrNull(configured.source) ?? "configuration, not an observation",
  };
}

export interface PairResult {
  deviceId: string;
  hostId: string;
  hostName: string | null;
  confirmationCode: string;
  projects: string[];
  status: string;
}

/** One page of conversation-style items as the gateway returns it: ascending by sequence, plus the resume cursor. */
export interface ConversationPageLike<T> {
  items: T[];
  next_after: number;
}

export interface ConversationTailOptions {
  /** Newest event sequence the project knows (`snapshot.head_seq`). Null/0 means unknown: page from the start. */
  headSeq?: number | null;
  /** Items requested per call; the gateway caps a conversation page at 1000. */
  pageSize?: number;
  /** Hard bound on requests, so a broken or stalled cursor cannot hang the screen. */
  maxPages?: number;
}

/**
 * Load the **latest** conversation items, newest included, with bounded requests.
 *
 * D6 (R5) root cause: the conversation endpoint only pages forward (`after` + `next_after`, ascending), and the old
 * screen walked it from sequence 0 with a fixed budget of 20 x 500 = 10,000 items. Once a project's principal/owner
 * history exceeded that budget (every principal tool event also counts), the walk stopped inside the oldest 10,000
 * items and never reached the current mission, so both checkpoints showed the same five early messages.
 *
 * The newest item's sequence is found instead of replaying history: with `snapshot.head_seq` as the upper bound, a
 * one-item probe walks backwards exponentially until a window is non-empty, then a binary search finds the largest
 * cursor whose page is non-empty. The item just after that cursor is the newest, so one page back from it returns the
 * latest messages. An unknown head falls back to a bounded forward walk (the previous behaviour).
 */
export async function collectConversationTail<T>(
  page: (after: number, limit: number) => Promise<ConversationPageLike<T>>,
  options: ConversationTailOptions = {},
): Promise<T[]> {
  const pageSize = Math.max(1, options.pageSize ?? 1000);
  const maxRequests = Math.max(2, options.maxPages ?? 48);
  const knownHead = typeof options.headSeq === "number" && options.headSeq > 0 ? options.headSeq : null;

  // No snapshot: keep the forward walk, but bound it so a stalled cursor cannot hang the screen.
  if (knownHead === null) {
    const items: T[] = [];
    let after = 0;
    for (let request = 0; request < maxRequests; request++) {
      const chunk = await page(after, pageSize);
      items.push(...chunk.items);
      const advanced = typeof chunk.next_after === "number" ? chunk.next_after : after;
      if (chunk.items.length < pageSize || advanced <= after) break;
      after = advanced;
    }
    return items;
  }

  let requests = 0;
  const probe = async (after: number) => {
    requests += 1;
    return page(after, 1);
  };

  // Nothing is newer than `head`, so that cursor is known empty. Walk backwards until a window has an item.
  let step = pageSize;
  let nonEmpty = Math.max(0, knownHead - step);
  let empty = knownHead;
  let found = await probe(nonEmpty);
  while (found.items.length === 0 && nonEmpty > 0 && requests < maxRequests) {
    empty = nonEmpty;
    step *= 2;
    nonEmpty = Math.max(0, knownHead - step);
    found = await probe(nonEmpty);
  }
  if (found.items.length === 0) return [];

  // Binary search the largest cursor with a non-empty page; the item at cursor + 1 is the newest conversation item.
  let low = nonEmpty; // non-empty (just probed)
  let high = empty;   // empty
  while (low + 1 < high && requests < maxRequests) {
    const mid = Math.floor((low + high) / 2);
    const candidate = await probe(mid);
    if (candidate.items.length > 0) low = mid;
    else high = mid;
  }

  // A window of at most `pageSize` event sequences holds at most `pageSize` items, so one page back from the newest
  // includes it without replaying the history.
  const items: T[] = [];
  let after = Math.max(0, low + 1 - pageSize);
  for (;;) {
    const chunk = await page(after, pageSize);
    requests += 1;
    items.push(...chunk.items);
    const advanced = typeof chunk.next_after === "number" ? chunk.next_after : after;
    if (chunk.items.length < pageSize || advanced <= after || advanced >= knownHead) break;
    if (requests >= maxRequests) break;
    after = advanced;
  }
  return items;
}

export interface MobileClientOptions {
  baseUrl?: string;
  fetch?: typeof fetch;
  storage: CredentialStore;
  now?: () => number;
  random?: (n: number) => Uint8Array;
}

interface PairResponse {
  device_id: string;
  device_key: string;
  confirmation_code: string;
  status?: string;
  projects?: string[];
  host?: { host_id?: string; name?: string | null };
  host_proof?: string;
  host_key?: { alg?: string; public_raw?: string; key_id?: string };
  host_key_signature?: string;
}

const HOST_ID_RE = /^h-[0-9a-f]{20}$/;
const HOST_MISMATCH = "This server is not the NEXUS host this app was paired with. Nothing it sent was used.";

// ------------------------------------------------------------------------------------------------ encoding

function toBase64Url(bytes: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function toHex(bytes: Uint8Array): string {
  let out = "";
  for (let i = 0; i < bytes.length; i++) out += bytes[i].toString(16).padStart(2, "0");
  return out;
}

function toBytes(body: Uint8Array | ArrayBuffer | string | null | undefined): Uint8Array {
  if (body == null) return new Uint8Array(0);
  if (typeof body === "string") return encoder.encode(body);
  if (body instanceof Uint8Array) return body;
  return new Uint8Array(body);
}

function isCryptoKey(key: CryptoKey | Uint8Array | ArrayBuffer): key is CryptoKey {
  return typeof CryptoKey !== "undefined" && key instanceof CryptoKey;
}

function defaultRandom(n: number): Uint8Array {
  return crypto.getRandomValues(new Uint8Array(n));
}

// ------------------------------------------------------------------------------------------------ signing

/**
 * The exact request signature from gateway.sign: HMAC-SHA-256 over
 * `METHOD\npath+query\nts\nnonce\nhex(SHA-256(body))`, base64url without padding.
 * `key` is either an imported HMAC CryptoKey or the raw 32-byte secret.
 */
export async function signRequest(
  key: CryptoKey | Uint8Array | ArrayBuffer,
  method: string,
  pathWithQuery: string,
  ts: number,
  nonce: string,
  body: Uint8Array | ArrayBuffer | string = new Uint8Array(0),
): Promise<string> {
  const bodyBytes = toBytes(body);
  const digest = await crypto.subtle.digest("SHA-256", bodyBytes as BufferSource);
  const message = `${method.toUpperCase()}\n${pathWithQuery}\n${String(ts)}\n${nonce}\n${toHex(new Uint8Array(digest))}`;
  const signingKey = isCryptoKey(key)
    ? key
    : await crypto.subtle.importKey("raw", toBytes(key) as BufferSource, HMAC, false, ["sign"]);
  const signature = await crypto.subtle.sign("HMAC", signingKey, encoder.encode(message) as BufferSource);
  return toBase64Url(new Uint8Array(signature));
}

async function hmacBase64Url(key: CryptoKey, message: string): Promise<string> {
  const signature = await crypto.subtle.sign("HMAC", key, encoder.encode(message) as BufferSource);
  return toBase64Url(new Uint8Array(signature));
}

/** gateway.host_proof: HMAC-SHA-256 keyed with the one-time pairing secret over `nexus-host-proof/1\nhost\ndevice`. */
export async function hostProof(secret: string, hostId: string, deviceId: string): Promise<string> {
  const key = await crypto.subtle.importKey("raw", encoder.encode(secret) as BufferSource, HMAC, false, ["sign"]);
  return hmacBase64Url(key, `nexus-host-proof/1\n${hostId}\n${deviceId}`);
}

/** gateway.response_signature: device-key HMAC over `nexus-response/1\nhost\nrequest nonce\nstatus\nhex(SHA-256(body))`. */
export async function responseSignature(key: CryptoKey | Uint8Array | ArrayBuffer, hostId: string, nonce: string,
                                        status: number, body: Uint8Array): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", body as BufferSource);
  const signingKey = isCryptoKey(key)
    ? key
    : await crypto.subtle.importKey("raw", toBytes(key) as BufferSource, HMAC, false, ["sign"]);
  return hmacBase64Url(signingKey, `nexus-response/1\n${hostId}\n${nonce}\n${status}\n${toHex(new Uint8Array(digest))}`);
}

async function sha256Hex(bytes: Uint8Array): Promise<string> {
  return toHex(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes as BufferSource)));
}

function fromBase64Url(value: string): Uint8Array {
  const b64 = value.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (value.length % 4)) % 4);
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

/** hostkey.key_id: "hk-" + first 20 hex characters of SHA-256 over the raw public key. */
export async function hostKeyId(publicRawB64: string): Promise<string> {
  return `hk-${(await sha256Hex(fromBase64Url(publicRawB64))).slice(0, 20)}`;
}

/** Verify an ES256 (P-256, SHA-256, r||s) signature by the host's identity key over `message`. */
export async function verifyHostSignature(publicRawB64: string, message: string, signatureB64: string): Promise<boolean> {
  try {
    const key = await crypto.subtle.importKey("raw", fromBase64Url(publicRawB64) as BufferSource,
                                              { name: "ECDSA", namedCurve: "P-256" }, false, ["verify"]);
    return await crypto.subtle.verify({ name: "ECDSA", hash: "SHA-256" }, key,
                                      fromBase64Url(signatureB64) as BufferSource, encoder.encode(message) as BufferSource);
  } catch {
    return false;
  }
}

function sameString(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

// ------------------------------------------------------------------------------------------------ client

export class MobileClient {
  private readonly baseUrl: string;
  private readonly doFetch: typeof fetch;
  private readonly storage: CredentialStore;
  private readonly now: () => number;
  private readonly random: (n: number) => Uint8Array;

  constructor(options: MobileClientOptions) {
    this.baseUrl = options.baseUrl ?? "";
    this.doFetch = options.fetch ?? ((input, init) => fetch(input, init));
    this.storage = options.storage;
    this.now = options.now ?? (() => Date.now());
    this.random = options.random ?? defaultRandom;
  }

  /** Redeem a one-time pairing secret (unsigned POST /r/v1/pair). Stores a pending credential, returns the code. */
  async pair(secret: string): Promise<PairResult> {
    const path = "/r/v1/pair";
    const body = encoder.encode(JSON.stringify({ pairing_secret: secret }));
    let response: Response;
    try {
      response = await this.doFetch(this.url(path), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body,
      });
    } catch {
      throw new MobileError("network", "network request failed");
    }
    if (response.status === 403) {
      throw new MobileError("forbidden", "pairing refused (secret invalid, used or expired)", { status: 403 });
    }
    if (!response.ok) throw await this.errorFor(response, null);

    const data = (await response.json()) as PairResponse;
    // D59: only the host that issued this one-time secret can compute the proof; it binds the host id to the device.
    const hostId = data.host?.host_id ?? "";
    if (!HOST_ID_RE.test(hostId) || typeof data.host_proof !== "string"
        || !sameString(data.host_proof, await hostProof(secret, hostId, data.device_id))) {
      throw new MobileError("host_mismatch", "The host could not prove its identity; pairing was not stored.");
    }
    // D59 stage 2: the host's identity key, bound to this pairing by its signature; the device pins it.
    const hk = data.host_key;
    if (!hk || hk.alg !== "ES256" || typeof hk.public_raw !== "string" || typeof hk.key_id !== "string"
        || hk.key_id !== await hostKeyId(hk.public_raw) || typeof data.host_key_signature !== "string"
        || !await verifyHostSignature(hk.public_raw,
          `nexus-host-key/1\n${hostId}\n${data.device_id}\n${data.host_proof}\n${hk.key_id}`, data.host_key_signature)) {
      throw new MobileError("host_mismatch", "The host's identity key could not be verified; pairing was not stored.");
    }
    const key = await importDeviceKey(data.device_key);
    const credential: Credential = {
      deviceId: data.device_id,
      hostId,
      hostName: data.host?.name ?? null,
      hostKey: { keyId: hk.key_id, publicRaw: hk.public_raw },
      key,
      projects: data.projects ?? [],
      status: "pending",
    };
    const result: PairResult = {
      deviceId: data.device_id,
      hostId,
      hostName: credential.hostName ?? null,
      confirmationCode: data.confirmation_code,
      projects: credential.projects,
      status: "pending",
    };
    let previous: Credential | null = null;
    try {
      previous = await this.storage.load();
    } catch {
      previous = null;
    }
    if (previous?.hostKey && previous.hostKey.keyId !== hk.key_id) {
      // A different identity at this address: reinstalled or replaced host. Never silently re-pinned.
      const error = new MobileError("host_changed",
        `This address now presents a different NEXUS host identity (${hk.key_id}, previously ${previous.hostKey.keyId}).`);
      error.accept = async () => { await this.storage.save(credential); return result; };
      throw error;
    }
    await this.storage.save(credential);
    return {
      deviceId: data.device_id,
      hostId,
      hostName: credential.hostName ?? null,
      confirmationCode: data.confirmation_code,
      projects: credential.projects,
      status: "pending",
    };
  }

  /** Signed GET. A 200 confirms the device and promotes a pending credential to active. */
  async get<T>(pathWithQuery: string): Promise<T> {
    const credential = await this.credential();
    const result = await this.signedFetch(credential, "GET", pathWithQuery, new Uint8Array(0));
    if ("networkError" in result) throw new MobileError("network", "network request failed");
    if (!result.response.ok) throw await this.errorFor(result.response, credential);
    const data = await this.verifiedBody(result, credential);
    await this.markActive(credential);
    return data as T;
  }

  /**
   * Signed POST /r/v1/projects/{id}/commands. A fetch rejection is retried up to two times with the same command id
   * and byte-identical body but a fresh timestamp, nonce and signature. An HTTP response is never retried.
   */
  async command(
    projectId: string,
    kind: string,
    args: Record<string, unknown>,
    options: { confirmed?: boolean } = {},
  ): Promise<CommandReceipt> {
    const credential = await this.credential();
    const commandId = this.newCommandId(credential.deviceId, this.now());
    if (!COMMAND_ID_RE.test(commandId) || commandId.length > 80) {
      throw new MobileError("http", "could not build a valid command id");
    }
    const payload: Record<string, unknown> = { command_id: commandId, kind, args };
    if (options.confirmed === true) payload.confirmed = true;
    const bodyBytes = encoder.encode(JSON.stringify(payload));
    const path = `/r/v1/projects/${encodeURIComponent(projectId)}/commands`;

    for (let attempt = 0; attempt < MAX_ATTEMPTS; attempt++) {
      const result = await this.signedFetch(credential, "POST", path, bodyBytes);
      // Only a rejected fetch is retried; any HTTP response (including 5xx) is final.
      if ("networkError" in result) continue;
      if (!result.response.ok) throw await this.errorFor(result.response, credential);
      const receipt = await this.verifiedBody(result, credential);
      await this.markActive(credential);
      return receipt as CommandReceipt;
    }
    throw new MobileError("network", "network request failed");
  }

  /** D59 stage 2: ask the host to prove possession of the pinned identity key for a fresh request. */
  async verifyHostKey(): Promise<boolean> {
    const credential = await this.credential();
    if (!credential.hostKey) return false;
    const result = await this.signedFetch(credential, "GET", "/r/v1/host", new Uint8Array(0));
    if ("networkError" in result) throw new MobileError("network", "network request failed");
    if (!result.response.ok) throw await this.errorFor(result.response, credential);
    const body = await this.verifiedBody(result, credential) as { host_key?: { key_id?: string }; key_check?: string };
    const ok = body.host_key?.key_id === credential.hostKey.keyId && typeof body.key_check === "string"
      && await verifyHostSignature(credential.hostKey.publicRaw,
        `nexus-host-key-check/1\n${credential.hostId}\n${result.nonce}`, body.key_check);
    if (!ok) throw new MobileError("host_mismatch", HOST_MISMATCH);
    // G7/T6B: a verified successful signed response means the workstation accepts this device again.
    await this.markActive(credential);
    return true;
  }

  /**
   * G7/T6B: true when a signed-revocation confirmation marked this pairing as needing re-pairing. The credential is
   * never deleted automatically; the flag is stored with it so a reload still shows the notice. A credential stored
   * before the flag existed reports false. A successful new pairing replaces the credential and clears the flag.
   */
  async needsRepair(): Promise<boolean> {
    try {
      const credential = (await this.storage.load()) as StoredCredential | null;
      return credential?.needsRepair === true;
    } catch {
      return false;
    }
  }

  /** Poll for confirmation: true on 200, false on the gateway's 401 for a still-pending device. */
  async checkConfirmed(): Promise<boolean> {
    try {
      await this.get<unknown>("/r/v1/projects");
      // D59 stage 2: on confirmation, the host also proves the pinned identity key for a fresh request.
      if ((await this.storage.load())?.hostKey) await this.verifyHostKey();
      return true;
    } catch (error) {
      if (error instanceof MobileError && error.kind === "unauthorized" && error.pending === true) return false;
      throw error;
    }
  }

  // ---------------------------------------------------------------------------------------------- internals

  private url(pathWithQuery: string): string {
    return `${this.baseUrl}${pathWithQuery}`;
  }

  private async credential(): Promise<StoredCredential> {
    const credential = (await this.storage.load()) as StoredCredential | null;
    if (!credential) throw new MobileError("unauthorized", "not paired", { pending: false });
    if (!HOST_ID_RE.test(credential.hostId ?? "")) {
      // Paired before host identity existed (D59): it cannot verify responses, so it must pair once more.
      await this.storage.clear();
      throw new MobileError("unauthorized", "pair again once: this pairing predates host verification", { pending: false });
    }
    return credential;
  }

  /** D59: a successful response is used only when it comes from the paired host and is signed for this request. */
  private async verifiedBody(result: { response: Response; nonce: string }, credential: Credential): Promise<unknown> {
    const { response, nonce } = result;
    const host = response.headers.get("X-Nexus-Host") ?? "";
    const signature = response.headers.get("X-Nexus-Response-Signature") ?? "";
    const body = new Uint8Array(await response.arrayBuffer());
    if (host !== credential.hostId || !signature
        || !sameString(signature, await responseSignature(credential.key, host, nonce, response.status, body))) {
      throw new MobileError("host_mismatch", HOST_MISMATCH, { status: response.status });
    }
    return JSON.parse(new TextDecoder().decode(body));
  }

  private newCommandId(deviceId: string, timestamp: number): string {
    // Only [A-Za-z0-9-] (hex suffix); the gateway also requires the device id prefix (D49/D52).
    return `${deviceId}-${timestamp}-${toHex(this.random(6))}`;
  }

  private async markActive(credential: Credential): Promise<void> {
    const stored = credential as StoredCredential;
    // A successful signed response also clears needsRepair (G7/T6B) without replacing the credential.
    if (stored.status === "active" && stored.needsRepair !== true) return;
    const next: StoredCredential = { ...stored, status: "active", needsRepair: false };
    await this.storage.save(next);
  }

  /** G7/T6B: record that the device must re-pair, keeping the credential in place (a flag, not a deletion). */
  private async setNeedsRepair(credential: Credential): Promise<void> {
    const next: StoredCredential = { ...(credential as StoredCredential), needsRepair: true };
    await this.storage.save(next);
  }

  private async signedFetch(
    credential: Credential,
    method: "GET" | "POST",
    pathWithQuery: string,
    bodyBytes: Uint8Array,
  ): Promise<{ response: Response; nonce: string } | { networkError: unknown }> {
    const timestamp = this.now();
    const nonce = toBase64Url(this.random(NONCE_BYTES));
    const signature = await signRequest(credential.key, method, pathWithQuery, timestamp, nonce, bodyBytes);
    const headers: Record<string, string> = {
      "X-Nexus-Device": credential.deviceId,
      "X-Nexus-Timestamp": String(timestamp),
      "X-Nexus-Nonce": nonce,
      "X-Nexus-Signature": signature,
    };
    const init: RequestInit = { method, headers };
    if (method === "POST") {
      headers["Content-Type"] = "application/json";
      init.body = bodyBytes as BodyInit;
    }
    try {
      return { response: await this.doFetch(this.url(pathWithQuery), init), nonce };
    } catch (networkError) {
      return { networkError };
    }
  }

  private async errorFor(response: Response, credential: Credential | null): Promise<MobileError> {
    const status = response.status;
    const serverMessage = await this.serverMessage(response);
    if (status === 429) {
      return new MobileError("rate_limited", "Too many requests; NEXUS will accept requests again shortly.", { status });
    }
    if (status === 401 && serverMessage === "clock") {
      return new MobileError("clock", "This phone's clock differs too much from the workstation's; fix the time and retry.",
                             { status });
    }
    if (status === 401) {
      const pending = credential?.status === "pending";
      if (pending) {
        // Not confirmed yet: keep the credential so polling can recover.
        return new MobileError("unauthorized", "device is not yet confirmed on the workstation", { status, pending });
      }
      // D63 (owner-decisions #7): a single 401 is not proof of revocation. Confirm with one fresh signed request
      // before discarding the pairing; anything but another credential refusal keeps it.
      if (credential && await this.confirmRevoked(credential)) {
        // G7/T6B: a 401 is not signed (the gateway signs authenticated responses), so a second one is not proof
        // enough to erase the pairing. Persist a needsRepair flag instead and never clear the credential; only a
        // successful new pairing replaces it.
        await this.setNeedsRepair(credential);
        return new MobileError("needs_repair", NEEDS_REPAIR_MESSAGE, { status, pending: false });
      }
      return new MobileError("http", "The workstation refused one request; the pairing is kept. Try again.", { status });
    }
    if (status === 403) return new MobileError("forbidden", serverMessage ?? "forbidden", { status });
    if (status === 428) return new MobileError("confirmation_required", serverMessage ?? "confirmation required", { status });
    if (status === 503) {
      return new MobileError("disabled", "Remote access is disabled on the workstation", { status });
    }
    return new MobileError("http", serverMessage ?? `request failed (${status})`, { status });
  }

  /** True only when a fresh signed request is refused again for the credential itself (not clock or rate). */
  private async confirmRevoked(credential: Credential): Promise<boolean> {
    const again = await this.signedFetch(credential, "GET", "/r/v1/projects", new Uint8Array(0));
    if ("networkError" in again || again.response.status !== 401) return false;
    return (await this.serverMessage(again.response)) !== "clock";
  }

  /** Read the gateway's `{"error": "..."}` text once; missing or non-JSON bodies map to null. */
  private async serverMessage(response: Response): Promise<string | null> {
    try {
      const text = await response.text();
      if (!text) return null;
      const parsed = JSON.parse(text) as { error?: unknown };
      return typeof parsed.error === "string" ? parsed.error : null;
    } catch {
      return null;
    }
  }
}
