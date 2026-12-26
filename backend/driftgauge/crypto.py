"""Application-level encryption.

One master key (from the environment or a secret manager) is expanded with HKDF into
purpose-specific keys. Every user gets a random data key, stored wrapped by the master
key. Sensitive columns are sealed with AES-256-GCM under the user's data key, bound to
the table, column and user through the associated data, so a ciphertext cannot be moved
to another row or user. Deleting a user's wrapped key makes their rows unreadable.
"""

import base64
import hashlib
import hmac
import json
import os
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

KEY_VERSION = b"v1"


class CryptoError(Exception):
    pass


def _derive(master: bytes, purpose: str) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(), length=32, salt=None, info=f"driftgauge/{purpose}".encode()
    ).derive(master)


def _seal(key: bytes, plaintext: bytes, aad: bytes) -> bytes:
    nonce = os.urandom(12)
    return KEY_VERSION + nonce + AESGCM(key).encrypt(nonce, plaintext, aad)


def _open(key: bytes, blob: bytes, aad: bytes) -> bytes:
    if blob[:2] != KEY_VERSION:
        raise CryptoError("unknown key version")
    try:
        return AESGCM(key).decrypt(blob[2:14], blob[14:], aad)
    except Exception as exc:  # cryptography raises InvalidTag without detail
        raise CryptoError("decryption failed") from exc


class KeyRing:
    def __init__(self, master_key_b64: str):
        try:
            master = base64.b64decode(master_key_b64, validate=True)
        except Exception as exc:
            raise CryptoError("master key is not valid base64") from exc
        if len(master) != 32:
            raise CryptoError("master key must be 32 bytes")
        self._wrap = _derive(master, "wrap")
        self._lookup = _derive(master, "lookup")

    # Keyed hash of the Epsilon ID user id: finds a person's rows without storing the id,
    # so a copy of the database alone does not say whose data it holds.
    def subject_lookup(self, subject: str) -> str:
        return hmac.new(self._lookup, subject.encode(), hashlib.sha256).hexdigest()

    def new_data_key(self, user_id: str) -> tuple[bytes, bytes]:
        dek = os.urandom(32)
        return dek, _seal(self._wrap, dek, f"users.dek:{user_id}".encode())

    def unwrap_data_key(self, wrapped: bytes, user_id: str) -> bytes:
        return _open(self._wrap, wrapped, f"users.dek:{user_id}".encode())


class UserCipher:
    """Seals and opens one user's column values."""

    def __init__(self, dek: bytes, user_id: str):
        self._dek = dek
        self._user_id = user_id

    def _aad(self, field: str) -> bytes:
        return f"{field}:{self._user_id}".encode()

    def seal_json(self, field: str, value: Any) -> bytes:
        data = json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
        return _seal(self._dek, data, self._aad(field))

    def open_json(self, field: str, blob: bytes) -> Any:
        return json.loads(_open(self._dek, blob, self._aad(field)))

    def fingerprint(self, value: str) -> str:
        """Keyed hash for de-duplicating imports without keeping the content."""
        return hmac.new(self._dek, value.encode(), hashlib.sha256).hexdigest()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def generate_master_key() -> str:
    return base64.b64encode(os.urandom(32)).decode()
