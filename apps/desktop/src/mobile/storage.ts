// NEXUS Mobile credential storage (mission R2, task R2-A; D52; docs/research/mobile/threat-model.md §4).
//
// The paired device key is never kept as a raw string in the client: it is imported through WebCrypto as a
// NON-EXTRACTABLE HMAC-SHA-256 key (`extractable: false`, usages `["sign"]`) and that CryptoKey object is what
// IndexedDB stores through the structured clone algorithm. Nothing is written to localStorage or sessionStorage.
//
// IndexedDB can be unavailable (private mode, storage eviction, a non-browser test runner). In that case
// `createCredentialStore` returns the in-memory fallback: pairing lasts for the session only and `persistent`
// is false so the UI can say so.

export type CredentialStatus = "pending" | "active";

/** The credential the signed client needs. The confirmation code shown during pairing is deliberately not part of it. */
export interface Credential {
  deviceId: string;
  /** The host this device paired with (D59), proven at pairing; every response must come from it. */
  hostId: string;
  hostName?: string | null;
  /** The host's pinned ES256 identity key (D59 stage 2): raw uncompressed P-256 point, base64url. */
  hostKey?: { keyId: string; publicRaw: string };
  key: CryptoKey;
  projects: string[];
  status: CredentialStatus;
}

export interface CredentialStore {
  load(): Promise<Credential | null>;
  save(c: Credential): Promise<void>;
  clear(): Promise<void>;
  /** False for the in-memory fallback: the pairing lasts for this session only. */
  persistent: boolean;
}

const HMAC: HmacImportParams = { name: "HMAC", hash: "SHA-256" };
const DB_NAME = "nexus-mobile";
const STORE_NAME = "credentials";
const RECORD_ID = 1;

/** base64url (RFC 4648 §5) without padding, as the gateway emits device keys. */
export function decodeBase64Url(value: string): Uint8Array {
  const normalised = value.replace(/-/g, "+").replace(/_/g, "/");
  const padded = normalised + "=".repeat((4 - (normalised.length % 4)) % 4);
  const binary = atob(padded);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) out[i] = binary.charCodeAt(i);
  return out;
}

/**
 * Import the gateway's raw device key as a non-extractable HMAC key. The raw bytes are discarded; only the
 * CryptoKey is ever handed to a CredentialStore.
 */
export async function importDeviceKey(rawBase64Url: string): Promise<CryptoKey> {
  const raw = decodeBase64Url(rawBase64Url);
  return crypto.subtle.importKey("raw", raw as BufferSource, HMAC, false, ["sign"]);
}

/** Session-only fallback. `persistent` is false so the UI can warn that re-pairing is needed after a reload. */
export class MemoryCredentialStore implements CredentialStore {
  readonly persistent = false;
  private credential: Credential | null = null;

  async load(): Promise<Credential | null> {
    return this.credential;
  }

  async save(c: Credential): Promise<void> {
    this.credential = c;
  }

  async clear(): Promise<void> {
    this.credential = null;
  }
}

interface StoredCredential {
  id: number;
  credential: Credential;
}

/**
 * One record in `nexus-mobile` / `credentials`. `save` stores the CryptoKey object itself, so a copied database
 * cannot be read back as key bytes: the browser will not export a non-extractable key.
 */
export class IndexedDbCredentialStore implements CredentialStore {
  readonly persistent = true;
  private db: IDBDatabase | null = null;

  /** Open (and create on first use) the database. Rejects when IndexedDB is unavailable or refuses to open. */
  open(): Promise<void> {
    return new Promise((resolve, reject) => {
      if (typeof indexedDB === "undefined") {
        reject(new Error("IndexedDB is unavailable"));
        return;
      }
      let request: IDBOpenDBRequest;
      try {
        request = indexedDB.open(DB_NAME, 1);
      } catch (error) {
        reject(error instanceof Error ? error : new Error("IndexedDB open failed"));
        return;
      }
      request.onupgradeneeded = () => {
        const db = request.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) db.createObjectStore(STORE_NAME, { keyPath: "id" });
      };
      request.onsuccess = () => {
        this.db = request.result;
        resolve();
      };
      request.onerror = () => reject(request.error ?? new Error("IndexedDB open failed"));
      request.onblocked = () => reject(new Error("IndexedDB open blocked"));
    });
  }

  private store(mode: IDBTransactionMode): IDBObjectStore {
    if (!this.db) throw new Error("IndexedDB credential store is not open");
    return this.db.transaction(STORE_NAME, mode).objectStore(STORE_NAME);
  }

  load(): Promise<Credential | null> {
    return new Promise((resolve, reject) => {
      const request = this.store("readonly").get(RECORD_ID);
      request.onsuccess = () => {
        const record = request.result as StoredCredential | undefined;
        resolve(record?.credential ?? null);
      };
      request.onerror = () => reject(request.error ?? new Error("IndexedDB read failed"));
    });
  }

  save(c: Credential): Promise<void> {
    return new Promise((resolve, reject) => {
      const record: StoredCredential = { id: RECORD_ID, credential: c };
      const request = this.store("readwrite").put(record);
      request.onsuccess = () => resolve();
      request.onerror = () => reject(request.error ?? new Error("IndexedDB write failed"));
    });
  }

  clear(): Promise<void> {
    return new Promise((resolve, reject) => {
      const request = this.store("readwrite").delete(RECORD_ID);
      request.onsuccess = () => resolve();
      request.onerror = () => reject(request.error ?? new Error("IndexedDB delete failed"));
    });
  }
}

/** Prefer IndexedDB; fall back to the session-only memory store when it is unavailable or fails to open. */
export async function createCredentialStore(): Promise<CredentialStore> {
  const indexedDb = new IndexedDbCredentialStore();
  try {
    await indexedDb.open();
    return indexedDb;
  } catch {
    return new MemoryCredentialStore();
  }
}
