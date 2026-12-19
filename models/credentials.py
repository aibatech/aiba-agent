from __future__ import annotations

import base64
import hashlib
import os

_PBKDF2_ITERATIONS = 600_000
_SALT_BYTES = 16
_V2_PREFIX = "v2:"


class CredentialError(RuntimeError):
    pass


class CredentialCipher:
    """Authenticated encryption for provider credentials at rest.

    New ciphertexts use a versioned envelope (``v2:<salt>:<fernet-token>``) with
    a per-record random salt and PBKDF2-HMAC-SHA256 key derivation. Legacy
    unsalted SHA-256 Fernet tokens remain readable via :meth:`decrypt` so
    existing ``providers.db`` records continue to work seamlessly.
    """

    def __init__(self, master_key: str | None = None):
        secret = (master_key or os.getenv("AIBA_MASTER_KEY", "")).strip()
        self.available = bool(secret)
        self._secret = secret.encode("utf-8") if secret else None
        self._fernet_cls = None
        self._legacy_fernet = None
        if secret:
            try:
                from cryptography.fernet import Fernet
            except ImportError as exc:
                raise CredentialError("Install cryptography to store provider credentials") from exc
            self._fernet_cls = Fernet
            legacy_key = base64.urlsafe_b64encode(hashlib.sha256(self._secret).digest())
            self._legacy_fernet = Fernet(legacy_key)

    def _derive_fernet(self, salt: bytes):
        derived = hashlib.pbkdf2_hmac(
            "sha256",
            self._secret,
            salt,
            _PBKDF2_ITERATIONS,
            dklen=32,
        )
        return self._fernet_cls(base64.urlsafe_b64encode(derived))

    def needs_reencrypt(self, value: str | None) -> bool:
        """Return True when a stored ciphertext uses the legacy v1 format."""
        return bool(value) and not value.startswith(_V2_PREFIX)

    def encrypt(self, value: str) -> str:
        if not self._fernet_cls or not self._secret:
            raise CredentialError("AIBA_MASTER_KEY is required to store API keys")
        salt = os.urandom(_SALT_BYTES)
        token = self._derive_fernet(salt).encrypt(value.encode("utf-8")).decode("ascii")
        b64_salt = base64.urlsafe_b64encode(salt).decode("ascii")
        return f"{_V2_PREFIX}{b64_salt}:{token}"

    def decrypt(self, value: str | None) -> str | None:
        if not value:
            return None
        if not self._fernet_cls or not self._secret:
            raise CredentialError("AIBA_MASTER_KEY is required to decrypt API keys")
        try:
            if value.startswith(_V2_PREFIX):
                b64_salt, token = value[len(_V2_PREFIX):].split(":", 1)
                salt = base64.urlsafe_b64decode(b64_salt.encode("ascii"))
                return self._derive_fernet(salt).decrypt(token.encode("ascii")).decode("utf-8")
            return self._legacy_fernet.decrypt(value.encode("utf-8")).decode("utf-8")
        except Exception as exc:
            raise CredentialError("Unable to decrypt credential; check AIBA_MASTER_KEY") from exc
