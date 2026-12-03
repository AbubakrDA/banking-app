"""Startup environment validation for BankingAIPlatform."""

import os
import pathlib
import sys

DEFAULT_DEV_SECRET = "banking-ai-platform-dev-secret-key-change-in-production-min32chars"


def _load_dotenv_if_present() -> None:
    backend_dir = pathlib.Path(__file__).resolve().parents[1]
    repo_root = backend_dir.parent
    for candidate in (backend_dir / ".env", repo_root / ".env"):
        if not candidate.is_file():
            continue
        for raw_line in candidate.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            os.environ.setdefault(key.strip(), val.strip())


def validate_env() -> list[str]:
    _load_dotenv_if_present()
    errors: list[str] = []
    app_env = (os.environ.get("APP_ENV") or os.environ.get("ENVIRONMENT") or "development").strip().lower()
    secret_key = (os.environ.get("SECRET_KEY") or "").strip()
    database_url = (os.environ.get("DATABASE_URL") or "").strip()
    allow_dev_jwt = (os.environ.get("ALLOW_DEV_STATIC_JWT_SECRET") or "true").strip().lower() in (
        "1",
        "true",
        "yes",
    )

    if not database_url:
        errors.append("DATABASE_URL is missing.")

    if app_env != "development":
        if not secret_key or secret_key == DEFAULT_DEV_SECRET or len(secret_key) < 32:
            errors.append(
                f"SECRET_KEY must be overridden with a 32+ char non-default secret when APP_ENV={app_env}."
            )
        if allow_dev_jwt:
            errors.append(
                f"ALLOW_DEV_STATIC_JWT_SECRET must be false when APP_ENV={app_env}."
            )
        log_encryption_key = (os.environ.get("LOG_ENCRYPTION_KEY") or "").strip()
        if not log_encryption_key:
            errors.append(
                f"LOG_ENCRYPTION_KEY must be set when APP_ENV={app_env}."
            )

    return errors


def main() -> int:
    errors = validate_env()
    if errors:
        for err in errors:
            print(f"ENV CHECK FAILED: {err}", file=sys.stderr)
        return 1
    print("ENV CHECK PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
