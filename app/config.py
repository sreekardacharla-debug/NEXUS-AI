import os
from pathlib import Path
from cryptography.fernet import Fernet

APP_NAME = "NEXUS AI"
DB_PATH = os.getenv("NEXUS_DB_PATH", "nexus.db")
ENVIRONMENT = os.getenv("NEXUS_ENV", "development").strip().lower()
_key = os.getenv("NEXUS_ENCRYPTION_KEY", "").strip()
if not _key:
    if ENVIRONMENT in {"production", "prod"}:
        raise RuntimeError("NEXUS_ENCRYPTION_KEY must be set in production; refusing to use an ephemeral key.")
    # Development convenience only. Never use this generated key for persistent data.
    _key = Fernet.generate_key().decode()
try:
    _cipher = Fernet(_key.encode())
except Exception as exc:
    if ENVIRONMENT in {"production", "prod"}:
        raise RuntimeError("NEXUS_ENCRYPTION_KEY is invalid for production.") from exc
    raise


def validate_runtime_config() -> dict:
    """Validate production secrets and writable persistence locations before startup."""
    environment = os.getenv("NEXUS_ENV", "development").strip().lower()
    data_dir = Path(os.getenv("NEXUS_DATA_DIR", ".")).expanduser().resolve()
    auth_db = Path(os.getenv("NEXUS_AUTH_DB", str(data_dir / "nexus_auth.db"))).expanduser().resolve()
    app_db = Path(os.getenv("NEXUS_DB_PATH", "nexus.db")).expanduser().resolve()
    key = os.getenv("NEXUS_ENCRYPTION_KEY", "").strip()
    if environment in {"production", "prod"}:
        if not key:
            raise RuntimeError("NEXUS_ENCRYPTION_KEY is required in production.")
        try:
            Fernet(key.encode())
        except Exception as exc:
            raise RuntimeError("NEXUS_ENCRYPTION_KEY must be a valid Fernet key.") from exc
    for directory in {data_dir, auth_db.parent, app_db.parent}:
        directory.mkdir(parents=True, exist_ok=True)
        if not os.access(directory, os.W_OK):
            raise RuntimeError(f"Configured persistence directory is not writable: {directory}")
    return {"environment": environment, "data_dir": str(data_dir),
            "auth_db_parent": str(auth_db.parent), "app_db_parent": str(app_db.parent),
            "auth_backend": "postgresql" if os.getenv("NEXUS_AUTH_DATABASE_URL", "").strip() else "sqlite",
            "persistent_key_configured": bool(key)}


def encrypt_secret(value: str) -> str:
    return _cipher.encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str:
    return _cipher.decrypt(value.encode()).decode()
