"""Minimal offline Sigstore bundle verification for release artifacts (owner mandate PYRT §1; D83).

Used to verify python.org release manifests (`windows-<ver>.json` + `.sigstore`) without installing a Sigstore client.
Depends only on the standard library and `cryptography` (already present). Checks, in order:

1. the bundle's message digest equals SHA-256 of the artifact;
2. the ECDSA signature over the artifact verifies with the leaf certificate's key;
3. the leaf certificate's identity (SAN e-mail) and OIDC issuer equal the expected publisher identity
   (python.org/downloads/metadata/sigstore);
4. the leaf chains to a Fulcio certificate authority of the Sigstore trusted root, and the log integration time lies
   within the leaf's validity window;
5. the Rekor entry body binds exactly this artifact digest, signature and certificate;
6. the RFC 6962 inclusion proof recomputes the stated root hash;
7. the checkpoint (signed tree head) carries that root and verifies with the Rekor log key of the trusted root.

Not done (stated honestly): TUF-verified retrieval of the trusted root (it is fetched over HTTPS from the
sigstore/root-signing repository and its hash recorded), and the signed entry timestamp (redundant with 6–7).
"""
from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.x509.oid import ExtensionOID

OID_ISSUER_V1 = x509.ObjectIdentifier("1.3.6.1.4.1.57264.1.1")
OID_ISSUER_V2 = x509.ObjectIdentifier("1.3.6.1.4.1.57264.1.8")


class VerificationError(Exception):
    pass


def _b64(s: str) -> bytes:
    return base64.b64decode(s)


def _verify_sig(pub, sig: bytes, data: bytes, algo=None) -> None:
    algo = algo or hashes.SHA256()
    if isinstance(pub, ec.EllipticCurvePublicKey):
        pub.verify(sig, data, ec.ECDSA(algo))
    elif isinstance(pub, rsa.RSAPublicKey):
        pub.verify(sig, data, padding.PKCS1v15(), algo)
    else:
        raise VerificationError(f"unsupported key type {type(pub).__name__}")


def _issuer_of(cert: x509.Certificate) -> str | None:
    for oid in (OID_ISSUER_V2, OID_ISSUER_V1):
        try:
            raw = cert.extensions.get_extension_for_oid(oid).value.value
        except x509.ExtensionNotFound:
            continue
        if oid == OID_ISSUER_V2 and raw[:1] == b"\x0c":  # DER UTF8String: tag, length, value
            n = raw[1]
            return raw[2:2 + n].decode() if n < 0x80 else raw[2 + (n & 0x7F):].decode()
        return raw.decode()
    return None


def _chain_ok(leaf: x509.Certificate, trusted_root: dict, when: datetime) -> str:
    for ca in trusted_root.get("certificateAuthorities", []):
        chain = [x509.load_der_x509_certificate(_b64(c["rawBytes"])) for c in ca["certChain"]["certificates"]]
        try:
            child = leaf
            for parent in chain:
                _verify_sig(parent.public_key(), child.signature, child.tbs_certificate_bytes, child.signature_hash_algorithm)
                child = parent
            start = ca.get("validFor", {}).get("start")
            if start and when < datetime.fromisoformat(start.replace("Z", "+00:00")):
                continue
            return ca.get("uri", "fulcio")
        except Exception:  # noqa: BLE001 - try the next CA
            continue
    raise VerificationError("leaf certificate does not chain to a trusted Fulcio CA")


def _rfc6962_root(leaf_hash: bytes, index: int, size: int, path: list[bytes]) -> bytes:
    """Recompute the Merkle root from an inclusion proof (RFC 9162 §2.1.3.2)."""
    fn, sn, r = index, size - 1, leaf_hash
    for p in path:
        if sn == 0:
            raise VerificationError("inclusion proof too long")
        if fn % 2 == 1 or fn == sn:
            r = hashlib.sha256(b"\x01" + p + r).digest()
            if fn % 2 == 0:
                while fn % 2 == 0 and fn != 0:
                    fn >>= 1
                    sn >>= 1
        else:
            r = hashlib.sha256(b"\x01" + r + p).digest()
        fn >>= 1
        sn >>= 1
    if sn != 0:
        raise VerificationError("inclusion proof too short")
    return r


def verify_bundle(artifact: bytes, bundle: dict, trusted_root: dict, identity: str, issuer: str) -> dict:
    """Verify a Sigstore bundle (v0.1–v0.3, messageSignature) for `artifact`. Returns facts; raises on failure."""
    digest = hashlib.sha256(artifact).digest()
    ms = bundle["messageSignature"]
    if _b64(ms["messageDigest"]["digest"]) != digest:
        raise VerificationError("bundle digest does not match the artifact")
    vm = bundle["verificationMaterial"]
    raw = vm["certificate"]["rawBytes"] if "certificate" in vm else vm["x509CertificateChain"]["certificates"][0]["rawBytes"]
    leaf = x509.load_der_x509_certificate(_b64(raw))
    sig = _b64(ms["signature"])
    _verify_sig(leaf.public_key(), sig, artifact)                                    # 2

    san = leaf.extensions.get_extension_for_oid(ExtensionOID.SUBJECT_ALTERNATIVE_NAME).value
    emails = san.get_values_for_type(x509.RFC822Name)
    uris = san.get_values_for_type(x509.UniformResourceIdentifier)
    if identity not in emails and identity not in uris:                              # 3
        raise VerificationError(f"certificate identity {emails or uris} != expected {identity}")
    got_issuer = _issuer_of(leaf)
    if got_issuer != issuer:
        raise VerificationError(f"certificate issuer {got_issuer!r} != expected {issuer!r}")

    entries = vm.get("tlogEntries") or []
    if not entries:
        raise VerificationError("no transparency log entry")
    e = entries[0]
    when = datetime.fromtimestamp(int(e["integratedTime"]), tz=timezone.utc)
    nb = getattr(leaf, "not_valid_before_utc", None) or leaf.not_valid_before.replace(tzinfo=timezone.utc)
    na = getattr(leaf, "not_valid_after_utc", None) or leaf.not_valid_after.replace(tzinfo=timezone.utc)
    if not (nb <= when <= na):                                                        # 4
        raise VerificationError(f"log time {when} outside certificate validity {nb}..{na}")
    ca = _chain_ok(leaf, trusted_root, when)

    body_raw = _b64(e["canonicalizedBody"])
    body = json.loads(body_raw)
    spec = body.get("spec", {})
    if body.get("kind") != "hashedrekord":
        raise VerificationError(f"unexpected log entry kind {body.get('kind')}")
    if spec["data"]["hash"]["value"] != digest.hex() or _b64(spec["signature"]["content"]) != sig:  # 5
        raise VerificationError("log entry does not bind this artifact and signature")
    logged_cert = x509.load_pem_x509_certificate(_b64(spec["signature"]["publicKey"]["content"]))
    if logged_cert.public_bytes(serialization.Encoding.DER) != leaf.public_bytes(serialization.Encoding.DER):
        raise VerificationError("log entry certificate differs from the bundle certificate")

    proof = e["inclusionProof"]
    leaf_hash = hashlib.sha256(b"\x00" + body_raw).digest()
    root = _rfc6962_root(leaf_hash, int(proof["logIndex"]), int(proof["treeSize"]), [_b64(h) for h in proof["hashes"]])
    if root != _b64(proof["rootHash"]):                                               # 6
        raise VerificationError("inclusion proof does not reproduce the root hash")

    note = proof["checkpoint"]["envelope"]                                            # 7
    text, _, sigs = note.partition("\n\n")
    lines = text.split("\n")
    if len(lines) < 3 or base64.b64decode(lines[2]) != root or int(lines[1]) != int(proof["treeSize"]):
        raise VerificationError("checkpoint does not match the proof")
    log_id = _b64(e["logId"]["keyId"])
    tlog = next((t for t in trusted_root.get("tlogs", []) if _b64(t["logId"]["keyId"]) == log_id), None)
    if tlog is None:
        raise VerificationError("log is not in the trusted root")
    log_key = serialization.load_der_public_key(_b64(tlog["publicKey"]["rawBytes"]))
    ok = False
    for line in sigs.strip().split("\n"):
        parts = line.split(" ")
        if len(parts) != 3 or not parts[1]:  # "<em dash> <key name> <base64(key hint + signature)>"
            continue
        try:
            blob = base64.b64decode(parts[2])
        except ValueError:
            continue
        try:
            _verify_sig(log_key, blob[4:], (text + "\n").encode())
            ok = True
            break
        except Exception:  # noqa: BLE001
            continue
    if not ok:
        raise VerificationError("checkpoint signature does not verify with the trusted log key")
    return {"identity": identity, "issuer": got_issuer, "integrated_time": when.isoformat(), "fulcio": ca,
            "log_index": int(e["logIndex"]), "tree_size": int(proof["treeSize"]), "rekor": tlog.get("baseUrl")}
