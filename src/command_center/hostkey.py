"""Host identity key, stage 2 of D59 §5: a per-host ECDSA P-256 key that paired devices pin.

- Generated once with Windows CNG (bcrypt.dll; no third-party dependency, POL2). The private key blob is stored only
  DPAPI-protected (user scope) in `<data root>/host.json`, so a copied data root does not carry a usable key.
- Signatures are IEEE P1363 (r||s, 64 bytes) over SHA-256 — exactly the format WebCrypto's ECDSA verify expects.
- The public key is published raw and uncompressed (0x04||X||Y, 65 bytes, base64url); `key_id` = "hk-" + the first
  20 hex characters of SHA-256(public key).
- A device pins the key at pairing. A different key on a later pairing at the same origin means the host was
  reinstalled or replaced; the phone refuses it unless the owner explicitly forgets the old host.
"""
from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import os
import sys
from ctypes import wintypes
from pathlib import Path

ALG = "ES256"
_BLOB_PUBLIC = "ECCPUBLICBLOB"
_BLOB_PRIVATE = "ECCPRIVATEBLOB"
_MAGIC_PUBLIC_P256 = 0x31534345   # BCRYPT_ECDSA_PUBLIC_P256_MAGIC ("ECS1")


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class _Cng:
    def __init__(self):
        if sys.platform != "win32":
            raise RuntimeError("the host identity key uses Windows CNG")
        self.b = ctypes.WinDLL("bcrypt")
        vp = ctypes.c_void_p
        self.b.BCryptOpenAlgorithmProvider.argtypes = [ctypes.POINTER(vp), wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.ULONG]
        self.b.BCryptGenerateKeyPair.argtypes = [vp, ctypes.POINTER(vp), wintypes.ULONG, wintypes.ULONG]
        self.b.BCryptFinalizeKeyPair.argtypes = [vp, wintypes.ULONG]
        self.b.BCryptExportKey.argtypes = [vp, vp, wintypes.LPCWSTR, vp, wintypes.ULONG, ctypes.POINTER(wintypes.ULONG), wintypes.ULONG]
        self.b.BCryptImportKeyPair.argtypes = [vp, vp, wintypes.LPCWSTR, ctypes.POINTER(vp), vp, wintypes.ULONG, wintypes.ULONG]
        self.b.BCryptSignHash.argtypes = [vp, vp, vp, wintypes.ULONG, vp, wintypes.ULONG, ctypes.POINTER(wintypes.ULONG), wintypes.ULONG]
        self.b.BCryptVerifySignature.argtypes = [vp, vp, vp, wintypes.ULONG, vp, wintypes.ULONG, wintypes.ULONG]
        self.b.BCryptDestroyKey.argtypes = [vp]
        self.b.BCryptCloseAlgorithmProvider.argtypes = [vp, wintypes.ULONG]
        self.alg = vp()
        self._ok(self.b.BCryptOpenAlgorithmProvider(ctypes.byref(self.alg), "ECDSA_P256", None, 0), "open ECDSA_P256")

    @staticmethod
    def _ok(status: int, what: str) -> None:
        if status != 0:
            raise OSError(f"CNG {what} failed: NTSTATUS 0x{status & 0xFFFFFFFF:08X}")

    def close(self) -> None:
        self.b.BCryptCloseAlgorithmProvider(self.alg, 0)

    def export(self, key, blob_type: str) -> bytes:
        n = wintypes.ULONG()
        self._ok(self.b.BCryptExportKey(key, None, blob_type, None, 0, ctypes.byref(n), 0), "export size")
        buf = ctypes.create_string_buffer(n.value)
        self._ok(self.b.BCryptExportKey(key, None, blob_type, buf, n, ctypes.byref(n), 0), "export")
        return buf.raw[:n.value]

    def generate(self) -> bytes:
        key = ctypes.c_void_p()
        self._ok(self.b.BCryptGenerateKeyPair(self.alg, ctypes.byref(key), 256, 0), "generate")
        try:
            self._ok(self.b.BCryptFinalizeKeyPair(key, 0), "finalize")
            return self.export(key, _BLOB_PRIVATE)
        finally:
            self.b.BCryptDestroyKey(key)

    def import_key(self, blob: bytes, blob_type: str):
        key = ctypes.c_void_p()
        buf = ctypes.create_string_buffer(blob, len(blob))
        self._ok(self.b.BCryptImportKeyPair(self.alg, None, blob_type, ctypes.byref(key), buf, len(blob), 0), "import")
        return key

    def sign(self, private_blob: bytes, digest: bytes) -> bytes:
        key = self.import_key(private_blob, _BLOB_PRIVATE)
        try:
            h = ctypes.create_string_buffer(digest, len(digest))
            n = wintypes.ULONG()
            self._ok(self.b.BCryptSignHash(key, None, h, len(digest), None, 0, ctypes.byref(n), 0), "sign size")
            sig = ctypes.create_string_buffer(n.value)
            self._ok(self.b.BCryptSignHash(key, None, h, len(digest), sig, n, ctypes.byref(n), 0), "sign")
            return sig.raw[:n.value]
        finally:
            self.b.BCryptDestroyKey(key)

    def verify(self, public_blob: bytes, digest: bytes, signature: bytes) -> bool:
        key = self.import_key(public_blob, _BLOB_PUBLIC)
        try:
            h = ctypes.create_string_buffer(digest, len(digest))
            s = ctypes.create_string_buffer(signature, len(signature))
            return self.b.BCryptVerifySignature(key, None, h, len(digest), s, len(signature), 0) == 0
        finally:
            self.b.BCryptDestroyKey(key)


def _public_from_private(private_blob: bytes) -> bytes:
    """BCRYPT_ECCKEY_BLOB header (magic, cbKey) + X + Y [+ d] -> raw uncompressed point 0x04||X||Y."""
    cb = int.from_bytes(private_blob[4:8], "little")
    return b"\x04" + private_blob[8:8 + 2 * cb]


def public_blob_from_raw(raw: bytes) -> bytes:
    if len(raw) != 65 or raw[0] != 4:
        raise ValueError("expected an uncompressed P-256 point")
    return _MAGIC_PUBLIC_P256.to_bytes(4, "little") + (32).to_bytes(4, "little") + raw[1:]


def key_id(public_raw: bytes) -> str:
    return "hk-" + hashlib.sha256(public_raw).hexdigest()[:20]


def ensure(data_root: Path) -> dict:
    """The host's public identity key, creating (and DPAPI-protecting) the key pair once. Returns
    {alg, public_raw (b64url), key_id}. Creation happens under host.host_lock and re-reads inside it, so concurrent
    first pairings agree on one key (D72, G13)."""
    import host
    k = host.identity(data_root).get("identity_key")
    if not k:
        with host.host_lock(data_root):
            ident = host.identity(data_root)
            k = ident.get("identity_key") or _create_key(data_root, ident)
    return {"alg": k["alg"], "public_raw": k["public_raw"], "key_id": k["key_id"]}


def _create_key(data_root: Path, ident: dict) -> dict:
    """Create the key pair and store it in host.json (the caller holds host.host_lock)."""
    import gateway
    import host
    cng = _Cng()
    try:
        priv = cng.generate()
    finally:
        cng.close()
    pub = _public_from_private(priv)
    k = {"alg": ALG, "public_raw": _b64(pub), "key_id": key_id(pub), "private_dpapi": _b64(gateway.protect(priv))}
    ident["identity_key"] = k
    host._write(data_root / "host.json", ident)  # unique temp name + atomic replace
    return k


def sign(data_root: Path, message: bytes) -> str:
    """ES256 signature (base64url, r||s) over SHA-256(message) with this host's identity key."""
    import gateway
    import host
    ensure(data_root)
    k = host.identity(data_root)["identity_key"]
    priv = gateway.unprotect(_unb64(k["private_dpapi"]))
    cng = _Cng()
    try:
        return _b64(cng.sign(priv, hashlib.sha256(message).digest()))
    finally:
        cng.close()


def verify(public_raw_b64: str, message: bytes, signature_b64: str) -> bool:
    cng = _Cng()
    try:
        return cng.verify(public_blob_from_raw(_unb64(public_raw_b64)), hashlib.sha256(message).digest(),
                          _unb64(signature_b64))
    except (OSError, ValueError):
        return False
    finally:
        cng.close()


def pairing_message(host_id: str, device_id: str, host_proof: str, key_id_: str) -> bytes:
    return "\n".join(["nexus-host-key/1", host_id, device_id, host_proof, key_id_]).encode()
