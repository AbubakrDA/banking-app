"""At-rest Fernet encryption helpers and SQLAlchemy column types for log payloads."""

import base64
import hashlib
import json
import logging
import os
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import JSON, Text
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

from app.core.config import settings

logger = logging.getLogger(__name__)
_PROCESS_EPHEMERAL_KEY: bytes | None = None


def _resolve_app_env() -> str:
    return (
        os.environ.get("APP_ENV")
        or os.environ.get("ENVIRONMENT")
        or settings.ENVIRONMENT
        or "development"
    ).strip().lower()


def _normalize_fernet_key(raw_key: str) -> bytes:
    candidate = raw_key.strip().encode()
    try:
        Fernet(candidate)
        return candidate
    except (ValueError, TypeError):
        digest = hashlib.sha256(candidate).digest()
        return base64.urlsafe_b64encode(digest)


def get_log_encryption_key() -> bytes:
    """Return the active Fernet key from LOG_ENCRYPTION_KEY; require it outside development."""
    global _PROCESS_EPHEMERAL_KEY
    env_key = (os.environ.get("LOG_ENCRYPTION_KEY") or settings.LOG_ENCRYPTION_KEY or "").strip()
    if env_key:
        return _normalize_fernet_key(env_key)

    app_env = _resolve_app_env()
    if app_env != "development":
        raise RuntimeError(
            f"LOG_ENCRYPTION_KEY must be set when APP_ENV={app_env} "
            "(in-memory key fallback is forbidden outside development)."
        )

    if _PROCESS_EPHEMERAL_KEY is None:
        logger.warning(
            "LOG_ENCRYPTION_KEY is not set in development; using an ephemeral in-memory key. "
            "Do not use outside development."
        )
        _PROCESS_EPHEMERAL_KEY = Fernet.generate_key()
    return _PROCESS_EPHEMERAL_KEY


def validate_log_encryption_startup() -> None:
    """Startup check verifying log encryption key availability for the active APP_ENV."""
    env_key = (os.environ.get("LOG_ENCRYPTION_KEY") or settings.LOG_ENCRYPTION_KEY or "").strip()
    app_env = _resolve_app_env()
    if not env_key and app_env == "development":
        logger.warning(
            "LOG_ENCRYPTION_KEY is not set in development; using an ephemeral in-memory key. "
            "Do not use outside development."
        )
    get_log_encryption_key()


def encrypt_str(plaintext: str, *, key: bytes | None = None) -> str:
    fernet = Fernet(key or get_log_encryption_key())
    token = fernet.encrypt(plaintext.encode()).decode()
    return f"enc:{token}"


def decrypt_str(ciphertext: str, *, key: bytes | None = None) -> str:
    if not ciphertext.startswith("enc:"):
        return ciphertext
    token = ciphertext[4:].encode()
    fernet = Fernet(key or get_log_encryption_key())
    try:
        return fernet.decrypt(token).decode()
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt protected log field with current key") from exc


class EncryptedJSON(TypeDecorator[dict[str, Any]]):
    """Stores JSON dictionaries encrypted at rest as {"_enc": "<fernet-token>"}."""

    impl = JSON
    cache_ok = True

    def process_bind_param(
        self,
        value: dict[str, Any] | None,
        dialect: Dialect,
    ) -> dict[str, Any] | None:
        if value is None:
            return None
        serialized = json.dumps(value, separators=(",", ":"), sort_keys=True, default=str)
        fernet = Fernet(get_log_encryption_key())
        token = fernet.encrypt(serialized.encode()).decode()
        return {"_enc": token}

    def process_result_value(
        self,
        value: dict[str, Any] | None,
        dialect: Dialect,
    ) -> dict[str, Any] | None:
        if value is None:
            return None
        if isinstance(value, dict) and "_enc" in value and len(value) == 1:
            token = str(value["_enc"]).encode()
            fernet = Fernet(get_log_encryption_key())
            try:
                decrypted = fernet.decrypt(token).decode()
                parsed = json.loads(decrypted)
                return parsed if isinstance(parsed, dict) else {"value": parsed}
            except InvalidToken:
                return {"_encrypted": True, "error": "decryption_failed"}
        return value


class EncryptedText(TypeDecorator[str]):
    """Stores text fields encrypted at rest with a leading 'enc:' prefix."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:
        if value is None:
            return None
        if value.startswith("enc:"):
            return value
        return encrypt_str(value)

    def process_result_value(self, value: str | None, dialect: Dialect) -> str | None:
        if value is None:
            return None
        if not value.startswith("enc:"):
            return value
        try:
            return decrypt_str(value)
        except ValueError:
            return "[ENCRYPTED_LOG_UNREADABLE]"
