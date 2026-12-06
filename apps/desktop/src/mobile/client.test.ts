// @vitest-environment node
// Contract tests for the NEXUS Mobile signed client (mission R2, task R2-A). Node >= 18 provides WebCrypto, so this
// file runs in the node environment. IndexedDB is absent in Node and the spec forbids adding fake-indexeddb, so the
// IndexedDB object-store round trip is covered by an explicit `it.skip` below instead.
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  collectConversationTail,
  hostKeyId,
  hostProof,
  MobileClient,
  verifyHostSignature,
  MobileError,
  responseSignature,
  signRequest,
  type CommandReceipt,
} from "./client";
import {
  createCredentialStore,
  decodeBase64Url,
  importDeviceKey,
  MemoryCredentialStore,
  type Credential,
  type CredentialStore,
} from "./storage";

// bytes 0..31, exactly the key the principal verified against gateway.sign (base64url below).
const KEY_B64 = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8";
const DEVICE_ID = "dev-0123456789";
const HOST_ID = "h-0123456789abcdef0123";
const TS = 1733360000000;

interface RecordedCall {
  url: string;
  init: RequestInit;
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function b64u(bytes: ArrayBuffer | Uint8Array): string {
  const u = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  let s = "";
  for (let i = 0; i < u.length; i++) s += String.fromCharCode(u[i]);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

/** A host identity key like hostkey.py's (ES256, raw public point, P1363 signatures). */
async function makeHostKey() {
  const pair = await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, true, ["sign", "verify"]);
  const publicRaw = b64u(await crypto.subtle.exportKey("raw", pair.publicKey));
  const keyId = await hostKeyId(publicRaw);
  const sign = async (message: string) =>
    b64u(await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, pair.privateKey, new TextEncoder().encode(message)));
  return { publicRaw, keyId, sign };
}

async function pairReply(secret: string, hk: Awaited<ReturnType<typeof makeHostKey>>, overrides: Record<string, unknown> = {}) {
  const proof = await hostProof(secret, HOST_ID, DEVICE_ID);
  return {
    device_id: DEVICE_ID, device_key: KEY_B64, confirmation_code: "123456", status: "pending", projects: ["alpha"],
    host: { host_id: HOST_ID, name: "Personal PC" }, host_proof: proof,
    host_key: { alg: "ES256", public_raw: hk.publicRaw, key_id: hk.keyId },
    host_key_signature: await hk.sign(`nexus-host-key/1\n${HOST_ID}\n${DEVICE_ID}\n${proof}\n${hk.keyId}`),
    ...overrides,
  };
}

/** Unsigned on purpose (a test of what an impersonating or replaced host would send). */
const UNSIGNED = "X-Test-Unsigned";

/** Like the real gateway (D59): a successful answer to a signed request carries the host id and a signature over
 *  the request nonce, status and exact body bytes, made with the device key. */
async function signAsHost(call: RecordedCall, res: Response, hostId = HOST_ID): Promise<Response> {
  const nonce = header(call.init, "X-Nexus-Nonce");
  if (!res.ok || !nonce || res.headers.get(UNSIGNED)) return res;
  const body = new Uint8Array(await res.arrayBuffer());
  const headers = new Headers(res.headers);
  headers.set("X-Nexus-Host", hostId);
  headers.set("X-Nexus-Response-Signature",
              await responseSignature(decodeBase64Url(KEY_B64), hostId, nonce, res.status, body));
  return new Response(body, { status: res.status, headers });
}

function recorder(handler: (call: RecordedCall, index: number) => Response | Promise<Response>) {
  const calls: RecordedCall[] = [];
  const fn = (async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const call: RecordedCall = { url: String(input), init: init ?? {} };
    calls.push(call);
    return signAsHost(call, await handler(call, calls.length - 1));
  }) as unknown as typeof fetch;
  return { fn, calls };
}

function sentBody(init: RequestInit): Uint8Array {
  return init.body as Uint8Array;
}

function header(init: RequestInit, name: string): string | undefined {
  return (init.headers as Record<string, string> | undefined)?.[name];
}

function bodyJson(init: RequestInit): Record<string, unknown> {
  return JSON.parse(new TextDecoder().decode(sentBody(init))) as Record<string, unknown>;
}

/** Distinct, deterministic random bytes for every call (valid alphabet once base64url/hex encoded). */
function sequenceRandom(): (n: number) => Uint8Array {
  let counter = 0;
  return (n: number) => {
    counter += 1;
    const out = new Uint8Array(n);
    out.fill(counter & 0xff);
    return out;
  };
}

async function credentialStore(status: Credential["status"] = "active"): Promise<MemoryCredentialStore> {
  const store = new MemoryCredentialStore();
  await store.save({
    deviceId: DEVICE_ID,
    hostId: HOST_ID,
    key: await importDeviceKey(KEY_B64),
    projects: ["alpha"],
    status,
  });
  return store;
}

function client(
  storage: CredentialStore,
  fetchImpl: typeof fetch,
  now: () => number = () => TS,
  random: (n: number) => Uint8Array = sequenceRandom(),
): MobileClient {
  return new MobileClient({ fetch: fetchImpl, storage, now, random });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("signRequest — gateway.sign vectors", () => {
  it("matches the POST vector with raw key bytes", async () => {
    const signature = await signRequest(
      decodeBase64Url(KEY_B64),
      "POST",
      "/r/v1/projects/alpha/commands",
      TS,
      "abcdefghijklmnop",
      '{"kind":"pause"}',
    );
    expect(signature).toBe("FIETXJSaeTg9qJPSc72VKK3dyRCmzNqsZA0-QevO9zk");
  });

  it("matches the GET vector with an imported (non-extractable) CryptoKey and an empty body", async () => {
    const key = await importDeviceKey(KEY_B64);
    expect(key.extractable).toBe(false);
    expect(key.usages).toEqual(["sign"]);
    const signature = await signRequest(
      key,
      "GET",
      "/r/v1/projects?x=1",
      TS,
      "ABCDEFGHIJKLMNOP",
      new Uint8Array(0),
    );
    expect(signature).toBe("dqbr1jr65smDlX2BR8GnVWELjf-_-F6-J54ljcavk9w");
  });
});

describe("MobileClient signed requests", () => {
  it("sets the full header set and signs exactly the path sent (GET, empty body)", async () => {
    const storage = await credentialStore();
    const credential = (await storage.load()) as Credential;
    const { fn, calls } = recorder(() => json({ projects: [], device: { id: DEVICE_ID } }));
    const path = "/r/v1/projects?x=1";
    await client(storage, fn).get(path);

    expect(calls).toHaveLength(1);
    expect(calls[0].url).toBe(path);
    const init = calls[0].init;
    expect(header(init, "X-Nexus-Device")).toBe(DEVICE_ID);
    expect(header(init, "X-Nexus-Timestamp")).toBe(String(TS));
    const nonce = header(init, "X-Nexus-Nonce") as string;
    expect(nonce).toMatch(/^[A-Za-z0-9_-]{16,64}$/);
    expect(sentBody(init)).toBeUndefined();
    const expected = await signRequest(credential.key, "GET", path, TS, nonce, new Uint8Array(0));
    expect(header(init, "X-Nexus-Signature")).toBe(expected);
  });

  it("signs exactly the bytes it sends for a command (POST)", async () => {
    const storage = await credentialStore();
    const credential = (await storage.load()) as Credential;
    const { fn, calls } = recorder(() =>
      json({ command_id: "x", state: "accepted", duplicate: false, supervisor_running: true, note: "" }, 202),
    );
    await client(storage, fn, () => 1_000_000).command("alpha", "pause", {});
    const { init } = calls[0];
    const bytes = sentBody(init);
    expect(bytes).toBeInstanceOf(Uint8Array);
    expect(header(init, "Content-Type")).toBe("application/json");
    const expected = await signRequest(
      credential.key,
      "POST",
      "/r/v1/projects/alpha/commands",
      1_000_000,
      header(init, "X-Nexus-Nonce") as string,
      bytes,
    );
    expect(header(init, "X-Nexus-Signature")).toBe(expected);
  });

  it("uses a fresh nonce for every request", async () => {
    const storage = await credentialStore();
    const { fn, calls } = recorder(() => json({ projects: [] }));
    const c = client(storage, fn);
    await c.get("/r/v1/projects");
    await c.get("/r/v1/projects");
    const nonces = calls.map((call) => header(call.init, "X-Nexus-Nonce") as string);
    expect(new Set(nonces).size).toBe(2);
    for (const nonce of nonces) {
      expect(nonce).toMatch(/^[A-Za-z0-9_-]{16,64}$/);
      expect(nonce).toHaveLength(32);
    }
  });

  it("promotes a pending credential to active on a successful signed request", async () => {
    const storage = await credentialStore("pending");
    const { fn } = recorder(() => json({ projects: [] }));
    await client(storage, fn).get("/r/v1/projects");
    expect((await storage.load())?.status).toBe("active");
  });
});

describe("MobileClient.command — idempotent retry and payload", () => {
  it("retries a network error with the same command id and body, fresh timestamp/nonce/signature, max 3 attempts", async () => {
    const storage = await credentialStore();
    let clock = 1_000_000;
    let attempts = 0;
    const { fn, calls } = recorder(() => {
      attempts += 1;
      if (attempts <= 2) return Promise.reject(new TypeError("network down"));
      return json({ command_id: "x", state: "accepted", duplicate: false, supervisor_running: true, note: "" }, 202);
    });
    const receipt: CommandReceipt = await client(storage, fn, () => (clock += 1000)).command("alpha", "pause", {});
    expect(receipt.state).toBe("accepted");
    expect(calls).toHaveLength(3);

    const bodies = calls.map((call) => Array.from(sentBody(call.init)));
    expect(bodies[1]).toEqual(bodies[0]);
    expect(bodies[2]).toEqual(bodies[0]);
    expect(bodyJson(calls[0].init).command_id).toBe(bodyJson(calls[2].init).command_id);

    const nonces = calls.map((call) => header(call.init, "X-Nexus-Nonce") as string);
    const signatures = calls.map((call) => header(call.init, "X-Nexus-Signature") as string);
    const timestamps = calls.map((call) => header(call.init, "X-Nexus-Timestamp") as string);
    expect(new Set(nonces).size).toBe(3);
    expect(new Set(signatures).size).toBe(3);
    expect(new Set(timestamps).size).toBe(3);
  });

  it("gives up with a network error after 3 rejected fetches", async () => {
    const storage = await credentialStore();
    const { fn, calls } = recorder(() => Promise.reject(new TypeError("network down")));
    await expect(client(storage, fn).command("alpha", "pause", {})).rejects.toMatchObject({ kind: "network" });
    expect(calls).toHaveLength(3);
  });

  it("never retries an HTTP response (500)", async () => {
    const storage = await credentialStore();
    const { fn, calls } = recorder(() => json({ error: "boom" }, 500));
    await expect(client(storage, fn).command("alpha", "pause", {})).rejects.toMatchObject({
      kind: "http",
      status: 500,
    });
    expect(calls).toHaveLength(1);
  });

  it("builds a command id of the required format and length", async () => {
    const storage = await credentialStore();
    const { fn, calls } = recorder(() =>
      json({ command_id: "x", state: "accepted", duplicate: false, supervisor_running: true, note: "" }, 202),
    );
    await client(storage, fn, () => 1_000_000).command("alpha", "pause", {});
    const id = bodyJson(calls[0].init).command_id as string;
    expect(id.startsWith(`${DEVICE_ID}-`)).toBe(true);
    expect(id).toMatch(/^[A-Za-z0-9-]{8,80}$/);
    expect(id.length).toBeLessThanOrEqual(80);
  });

  it("includes `confirmed` only when the caller asked for it", async () => {
    const storage = await credentialStore();
    const { fn, calls } = recorder(() =>
      json({ command_id: "x", state: "accepted", duplicate: false, supervisor_running: true, note: "" }, 202),
    );
    const c = client(storage, fn);
    await c.command("alpha", "pause", {});
    await c.command("alpha", "resume", { reason: "ok" }, { confirmed: true });
    await c.command("alpha", "resume", { reason: "ok" }, { confirmed: false });

    expect(bodyJson(calls[0].init)).not.toHaveProperty("confirmed");
    expect(bodyJson(calls[1].init).confirmed).toBe(true);
    expect(bodyJson(calls[2].init)).not.toHaveProperty("confirmed");
  });
});

describe("MobileClient error mapping", () => {
  it("keeps credentials on a pending 401 and reports pending", async () => {
    const storage = await credentialStore("pending");
    const { fn } = recorder(() => json({ error: "not authorized" }, 401));
    const error = await client(storage, fn).get("/r/v1/projects").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(MobileError);
    expect(error).toMatchObject({ kind: "unauthorized", pending: true, status: 401 });
    expect(await storage.load()).not.toBeNull();
  });

  it("keeps the credential and flags needs_repair on an active double 401 (G7: an impostor cannot un-pair)", async () => {
    const storage = await credentialStore("active");
    const before = await storage.load();
    // Both 401s are unsigned: the recorder signs only successful responses, exactly like the real gateway.
    const { fn, calls } = recorder(() => json({ error: "not authorized" }, 401));
    const error = await client(storage, fn).get("/r/v1/projects").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(MobileError);
    expect(error).toMatchObject({ kind: "needs_repair", status: 401, pending: false });
    expect((error as Error).message).toBe("This device is no longer accepted by the workstation — pair again");
    expect(calls).toHaveLength(2); // the initial request plus one D63 confirmation request
    const after = await storage.load();
    expect(after).not.toBeNull();
    expect(after?.deviceId).toBe(before?.deviceId); // the credential is never deleted automatically
    expect(await client(storage, fn).needsRepair()).toBe(true);
  });

  it("maps 503 to disabled with the fixed message", async () => {
    const storage = await credentialStore();
    const { fn } = recorder(() => json({ error: "remote access is disabled on the workstation" }, 503));
    await expect(client(storage, fn).get("/r/v1/projects")).rejects.toMatchObject({
      kind: "disabled",
      message: "Remote access is disabled on the workstation",
    });
  });

  it("maps 428 to confirmation_required", async () => {
    const storage = await credentialStore();
    const { fn } = recorder(() => json({ error: "confirmation required for this command" }, 428));
    await expect(client(storage, fn).command("alpha", "resume", {})).rejects.toMatchObject({
      kind: "confirmation_required",
      status: 428,
    });
  });

  it("maps 403 to forbidden and keeps the server's error text", async () => {
    const storage = await credentialStore();
    const { fn } = recorder(() => json({ error: "this command needs the workstation" }, 403));
    const error = await client(storage, fn).command("alpha", "approve", {}).catch((e: unknown) => e);
    expect(error).toMatchObject({ kind: "forbidden", status: 403 });
    expect((error as Error).message).toBe("this command needs the workstation");
  });

  it("maps checkConfirmed: true on 200, false on a pending 401", async () => {
    const active = await credentialStore("active");
    const ok = recorder(() => json({ projects: [] }));
    await expect(client(active, ok.fn).checkConfirmed()).resolves.toBe(true);

    const pending = await credentialStore("pending");
    const denied = recorder(() => json({ error: "not authorized" }, 401));
    await expect(client(pending, denied.fn).checkConfirmed()).resolves.toBe(false);
    expect(await pending.load()).not.toBeNull();
  });
});

describe("MobileClient.pair", () => {
  it("posts the secret unsigned, stores a pending credential and returns the confirmation code", async () => {
    const storage = new MemoryCredentialStore();
    const reply = await pairReply("one-time-secret", await makeHostKey());
    const { fn, calls } = recorder(() => json(reply));
    const result = await client(storage, fn).pair("one-time-secret");

    expect(calls).toHaveLength(1);
    expect(calls[0].url).toBe("/r/v1/pair");
    expect(header(calls[0].init, "X-Nexus-Signature")).toBeUndefined();
    expect(header(calls[0].init, "X-Nexus-Device")).toBeUndefined();
    expect(bodyJson(calls[0].init)).toEqual({ pairing_secret: "one-time-secret" });

    expect(result).toEqual({
      deviceId: DEVICE_ID,
      hostId: HOST_ID,
      hostName: "Personal PC",
      confirmationCode: "123456",
      projects: ["alpha"],
      status: "pending",
    });

    const credential = (await storage.load()) as Credential;
    expect(credential.deviceId).toBe(DEVICE_ID);
    expect(credential.hostId).toBe(HOST_ID);
    expect(credential.status).toBe("pending");
    expect(credential.projects).toEqual(["alpha"]);
    expect(credential.key).toBeInstanceOf(CryptoKey);
    expect(credential.key.extractable).toBe(false);
    expect(credential.key.usages).toEqual(["sign"]);
    expect(credential).not.toHaveProperty("confirmationCode");
  });

  it("maps a 403 to the exact pairing-refused message and stores nothing", async () => {
    const storage = new MemoryCredentialStore();
    const { fn } = recorder(() => json({ error: "pairing refused" }, 403));
    const error = await client(storage, fn).pair("bad").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(MobileError);
    expect(error).toMatchObject({ kind: "forbidden" });
    expect((error as Error).message).toBe("pairing refused (secret invalid, used or expired)");
    expect(await storage.load()).toBeNull();
  });
});

describe("host identity (D59)", () => {
  it("matches the gateway's host_proof and response_signature vectors", async () => {
    expect(await hostProof("one-time-secret", HOST_ID, DEVICE_ID)).toBe("vK4-aJMUZw1NPd4u1t1jDeZ3dt90HI6e8CQ6ROtd4ME");
    const body = new TextEncoder().encode('{"ok": true}');
    expect(await responseSignature(await importDeviceKey(KEY_B64), HOST_ID, "A".repeat(32), 200, body))
      .toBe("J9tuKdy4PDNxfRuZ-XQEyzjrSl5dtxO31DU0ftE-EI4");
  });

  it("verifies a host identity signature made by hostkey.py (Windows CNG) — cross-language vector", async () => {
    const v = { public_raw: "BMZHUcYDIohv-xOyV_roaaKLQ6CugDzCwxjNZJQLr91g1Fmjayq9A96kA4ygK45zvkOq1acsuSslbEhdMFTtoh8",
                key_id: "hk-8e13c0ef0fc28fef4e48",
                signature: "O78l_tNDpqXgq2h-hD2jhv91HgDNMTDo5qdI-g7eNaLixtZ71noGl60KFK9kwBga9MuFoVW4M8CVKBBEzeo0sQ" };
    const msg = `nexus-host-key/1\n${HOST_ID}\n${DEVICE_ID}\nvK4-aJMUZw1NPd4u1t1jDeZ3dt90HI6e8CQ6ROtd4ME\n${v.key_id}`;
    expect(await hostKeyId(v.public_raw)).toBe(v.key_id);
    expect(await verifyHostSignature(v.public_raw, msg, v.signature)).toBe(true);
    expect(await verifyHostSignature(v.public_raw, msg + "x", v.signature)).toBe(false);
  });

  it("pins the host key and refuses a different one unless the owner forgets the old host", async () => {
    const storage = new MemoryCredentialStore();
    const first = await makeHostKey();
    await client(storage, recorder(async () => json(await pairReply("s1", first))).fn).pair("s1");
    expect((await storage.load())?.hostKey?.keyId).toBe(first.keyId);
    const second = await makeHostKey();                                            // reinstalled or replaced host
    const error = await client(storage, recorder(async () => json(await pairReply("s2", second))).fn)
      .pair("s2").catch((e: unknown) => e) as MobileError;
    expect(error).toMatchObject({ kind: "host_changed" });
    expect((await storage.load())?.hostKey?.keyId).toBe(first.keyId);             // nothing replaced silently
    await error.accept?.();                                                        // the owner's explicit choice
    expect((await storage.load())?.hostKey?.keyId).toBe(second.keyId);
  });

  it("refuses a pairing whose host key signature or key id does not verify", async () => {
    const hk = await makeHostKey();
    const other = await makeHostKey();
    for (const override of [{ host_key_signature: await other.sign("anything") },
                            { host_key: { alg: "ES256", public_raw: other.publicRaw, key_id: hk.keyId } },
                            { host_key: undefined }]) {
      const storage = new MemoryCredentialStore();
      const reply = await pairReply("s", hk, override);
      const e = await client(storage, recorder(() => json(reply)).fn).pair("s").catch((x: unknown) => x);
      expect(e).toMatchObject({ kind: "host_mismatch" });
      expect(await storage.load()).toBeNull();
    }
  });

  it("verifyHostKey checks a fresh proof of the pinned key", async () => {
    const hk = await makeHostKey();
    const storage = await credentialStore();
    const c = (await storage.load()) as Credential;
    await storage.save({ ...c, hostKey: { keyId: hk.keyId, publicRaw: hk.publicRaw } });
    const good = recorder(async (call) => json({ host_id: HOST_ID, host_key: { key_id: hk.keyId },
      key_check: await hk.sign(`nexus-host-key-check/1\n${HOST_ID}\n${header(call.init, "X-Nexus-Nonce")}`) }));
    await expect(client(storage, good.fn).verifyHostKey()).resolves.toBe(true);
    const impostor = await makeHostKey();
    const bad = recorder(async (call) => json({ host_id: HOST_ID, host_key: { key_id: hk.keyId },
      key_check: await impostor.sign(`nexus-host-key-check/1\n${HOST_ID}\n${header(call.init, "X-Nexus-Nonce")}`) }));
    await expect(client(storage, bad.fn).verifyHostKey()).rejects.toMatchObject({ kind: "host_mismatch" });
  });

  it("refuses to store a pairing when the host cannot prove it issued the secret", async () => {
    for (const reply of [
      { host: { host_id: HOST_ID }, host_proof: await hostProof("another-secret", HOST_ID, DEVICE_ID) },
      { host: { host_id: HOST_ID } },
      { host: { host_id: "my-laptop" }, host_proof: await hostProof("one-time-secret", "my-laptop", DEVICE_ID) },
    ]) {
      const storage = new MemoryCredentialStore();
      const { fn } = recorder(() => json({ device_id: DEVICE_ID, device_key: KEY_B64, confirmation_code: "1",
                                           projects: ["alpha"], ...reply }));
      const error = await client(storage, fn).pair("one-time-secret").catch((e: unknown) => e);
      expect(error).toMatchObject({ kind: "host_mismatch" });
      expect(await storage.load()).toBeNull();
    }
  });

  it("uses a response only when it is signed by the paired host for this request", async () => {
    const storage = await credentialStore();
    await expect(client(storage, recorder(() => json({ projects: [] })).fn).get("/r/v1/projects"))
      .resolves.toEqual({ projects: [] });                                                    // legitimate path
    const unsigned = recorder(() => new Response('{"projects": ["evil"]}', { status: 200, headers: { [UNSIGNED]: "1" } }));
    await expect(client(storage, unsigned.fn).get("/r/v1/projects")).rejects.toMatchObject({ kind: "host_mismatch" });
    const otherHost = recorder(() => json({ projects: [] }));
    const fnOther = (async (input: RequestInfo | URL, init?: RequestInit) => {
      const res = await (otherHost.fn as (i: RequestInfo | URL, n?: RequestInit) => Promise<Response>)(input, init);
      const h = new Headers(res.headers);
      h.set("X-Nexus-Host", "h-ffffffffffffffffffff");                                      // replaced host
      return new Response(await res.arrayBuffer(), { status: res.status, headers: h });
    }) as unknown as typeof fetch;
    await expect(client(storage, fnOther).get("/r/v1/projects")).rejects.toMatchObject({ kind: "host_mismatch" });
    const tampered = (async (input: RequestInfo | URL, init?: RequestInit) => {
      const res = await (recorder(() => json({ projects: [] })).fn as (i: RequestInfo | URL, n?: RequestInit) => Promise<Response>)(input, init);
      return new Response('{"projects": ["tampered"]}', { status: 200, headers: res.headers });  // body swapped
    }) as unknown as typeof fetch;
    await expect(client(storage, tampered).get("/r/v1/projects")).rejects.toMatchObject({ kind: "host_mismatch" });
    expect(await storage.load()).not.toBeNull();                                  // an impostor cannot un-pair us
  });

  it("asks a pairing from before host verification to pair once more", async () => {
    const storage = new MemoryCredentialStore();
    await storage.save({ deviceId: DEVICE_ID, key: await importDeviceKey(KEY_B64), projects: ["alpha"],
                         status: "active" } as unknown as Credential);
    const { fn, calls } = recorder(() => json({ projects: [] }));
    await expect(client(storage, fn).get("/r/v1/projects")).rejects.toMatchObject({ kind: "unauthorized" });
    expect(calls).toHaveLength(0);
    expect(await storage.load()).toBeNull();
  });
});

describe("refusals that are not revocations (D63, owner-decisions #7; G7/T6B)", () => {
  it("keeps the pairing on a single transient 401 that a fresh request does not confirm", async () => {
    const storage = await credentialStore();
    const { fn, calls } = recorder((_c, i) => (i === 0 ? json({ error: "not authorized" }, 401) : json({ projects: [] })));
    await expect(client(storage, fn).get("/r/v1/projects")).rejects.toMatchObject({ kind: "http", status: 401 });
    expect(calls).toHaveLength(2);                                                // one confirming request
    expect(await storage.load()).not.toBeNull();
    expect(await client(storage, fn).needsRepair()).toBe(false);                  // a confirmation 200 sets no flag
  });

  it("keeps the credential and sets needs_repair when the confirming request is refused again", async () => {
    const storage = await credentialStore();
    const { fn, calls } = recorder(() => json({ error: "not authorized" }, 401));
    await expect(client(storage, fn).get("/r/v1/projects")).rejects.toMatchObject({
      kind: "needs_repair", pending: false,
    });
    expect(calls).toHaveLength(2);
    expect(await storage.load()).not.toBeNull();                                  // never cleared automatically
    expect(await client(storage, fn).needsRepair()).toBe(true);
  });

  it("sets no flag when the confirmation returns a clock refusal", async () => {
    const storage = await credentialStore();
    const { fn, calls } = recorder((_c, i) =>
      i === 0 ? json({ error: "not authorized" }, 401) : json({ error: "clock", server_time_ms: 1 }, 401));
    await expect(client(storage, fn).get("/r/v1/projects")).rejects.toMatchObject({ kind: "http", status: 401 });
    expect(calls).toHaveLength(2);
    expect(await storage.load()).not.toBeNull();
    expect(await client(storage, fn).needsRepair()).toBe(false);
  });

  it("keeps the pairing and sets no flag on 429 and on a clock refusal", async () => {
    const storage = await credentialStore();
    await expect(client(storage, recorder(() => json({ error: "too many requests" }, 429)).fn).get("/r/v1/projects"))
      .rejects.toMatchObject({ kind: "rate_limited" });
    await expect(client(storage, recorder(() => json({ error: "clock", server_time_ms: 1 }, 401)).fn).get("/r/v1/projects"))
      .rejects.toMatchObject({ kind: "clock" });
    expect(await storage.load()).not.toBeNull();
    expect(await client(storage, recorder(() => json({ projects: [] })).fn).needsRepair()).toBe(false);
  });

  it("persists the needs_repair flag across a new client on the same storage", async () => {
    const storage = await credentialStore();
    const { fn } = recorder(() => json({ error: "not authorized" }, 401));
    await client(storage, fn).get("/r/v1/projects").catch(() => undefined);
    const fresh = new MobileClient({ fetch: fn, storage });
    expect(await fresh.needsRepair()).toBe(true);
    expect(await storage.load()).not.toBeNull();
  });

  it("clears the flag on a later successful signed response without replacing the credential", async () => {
    const storage = await credentialStore();
    let deny = true;
    const { fn } = recorder(() => (deny ? json({ error: "not authorized" }, 401) : json({ projects: [] })));
    await client(storage, fn).get("/r/v1/projects").catch(() => undefined);
    expect(await client(storage, fn).needsRepair()).toBe(true);
    const deviceId = (await storage.load())?.deviceId;

    deny = false;                                                                 // the workstation accepts it again
    await expect(client(storage, fn).get("/r/v1/projects")).resolves.toEqual({ projects: [] });
    expect(await client(storage, fn).needsRepair()).toBe(false);
    expect((await storage.load())?.deviceId).toBe(deviceId);
  });

  it("replaces the credential and clears the flag only on a successful new pairing (D26)", async () => {
    const storage = await credentialStore();
    const denied = recorder(() => json({ error: "not authorized" }, 401));
    await client(storage, denied.fn).get("/r/v1/projects").catch(() => undefined);
    expect(await client(storage, denied.fn).needsRepair()).toBe(true);

    const hk = await makeHostKey();
    const reply = await pairReply("new-secret", hk);
    const paired = await client(storage, recorder(() => json(reply)).fn).pair("new-secret");
    expect(paired.confirmationCode).toBe("123456");
    const stored = await storage.load();
    expect(stored).not.toBeNull();
    expect(stored?.hostKey?.keyId).toBe(hk.keyId);                                // the new pairing replaced it
    expect(await client(storage, denied.fn).needsRepair()).toBe(false);           // and cleared the flag
  });

  it("keeps the old credential and the flag when a new pairing fails", async () => {
    const storage = await credentialStore();
    const denied = recorder(() => json({ error: "not authorized" }, 401));
    await client(storage, denied.fn).get("/r/v1/projects").catch(() => undefined);
    const before = await storage.load();

    await expect(client(storage, recorder(() => json({ error: "pairing refused" }, 403)).fn).pair("bad"))
      .rejects.toMatchObject({ kind: "forbidden" });
    expect((await storage.load())?.deviceId).toBe(before?.deviceId);
    expect(await client(storage, denied.fn).needsRepair()).toBe(true);
  });
});

describe("collectConversationTail (D6 freshness)", () => {
  it("loads the newest item from a long history instead of stopping in the oldest page", async () => {
    const all = Array.from({ length: 25_000 }, (_, i) => ({ seq: i + 1 }));
    const calls: { after: number; limit: number }[] = [];
    const page = async (after: number, limit: number) => {
      calls.push({ after, limit });
      const items = all.filter((x) => x.seq > after).slice(0, limit);
      return { items, next_after: items.length ? items[items.length - 1].seq : after };
    };
    const out = await collectConversationTail(page, { headSeq: 25_000, pageSize: 1000, maxPages: 48 });

    expect(out[out.length - 1].seq).toBe(25_000); // the newest message is included
    const finalPage = calls.filter((call) => call.limit === 1000).pop();
    expect(finalPage?.after).toBe(24_000);         // a tail window, not sequence 0
    expect(calls.length).toBeLessThanOrEqual(48);  // and stays bounded
  });

  it("finds a sparse newest item far from the head", async () => {
    const all = Array.from({ length: 3_000 }, (_, i) => ({ seq: i + 1 }));
    const page = async (after: number, limit: number) => {
      const items = all.filter((x) => x.seq > after).slice(0, limit);
      return { items, next_after: items.length ? items[items.length - 1].seq : after };
    };
    const out = await collectConversationTail(page, { headSeq: 100_000, pageSize: 1000, maxPages: 48 });
    expect(out[out.length - 1].seq).toBe(3_000);
  });

  it("returns nothing when the conversation is empty", async () => {
    const page = async (after: number) => ({ items: [], next_after: after });
    const out = await collectConversationTail(page, { headSeq: 5_000, pageSize: 1000 });
    expect(out).toEqual([]);
  });

  it("pages from the start when the head sequence is unknown and stops on a short page", async () => {
    const calls: number[] = [];
    const page = async (after: number, limit: number) => {
      calls.push(after);
      const items = [{ seq: 1 }, { seq: 2 }, { seq: 3 }]
        .filter((x) => x.seq > after)
        .slice(0, limit);
      return { items, next_after: items.length ? items[items.length - 1].seq : after };
    };
    const out = await collectConversationTail(page, { headSeq: null, pageSize: 1000 });
    expect(calls[0]).toBe(0);
    expect(out.map((x) => x.seq)).toEqual([1, 2, 3]);
  });

  it("stops when the cursor does not advance", async () => {
    let calls = 0;
    const page = async () => {
      calls += 1;
      return { items: Array.from({ length: 1000 }, () => ({ seq: 5 })), next_after: 5 };
    };
    await collectConversationTail(page, { headSeq: null, pageSize: 1000, maxPages: 10 });
    // One page advances the cursor to 5; the next sees the same cursor and stops instead of looping.
    expect(calls).toBe(2);
  });
});

describe("credential storage", () => {
  it("falls back to the session-only memory store when IndexedDB is unavailable", async () => {
    vi.stubGlobal("indexedDB", undefined);
    const store = await createCredentialStore();
    expect(store).toBeInstanceOf(MemoryCredentialStore);
    expect(store.persistent).toBe(false);
  });

  it("memory store round-trips and clears a credential", async () => {
    const store = await credentialStore("pending");
    expect((await store.load())?.status).toBe("pending");
    const loaded = (await store.load()) as Credential;
    await store.save({ ...loaded, status: "active" });
    expect((await store.load())?.status).toBe("active");
    await store.clear();
    expect(await store.load()).toBeNull();
  });

  // IndexedDB is not available in the node test environment and the task forbids adding fake-indexeddb, so the
  // object-store round trip cannot run here. The browser path is exercised only in a browser/manual check.
  it.skip("IndexedDbCredentialStore round-trips a non-extractable CryptoKey (needs browser or fake-indexeddb; none added)", () => {});
});
