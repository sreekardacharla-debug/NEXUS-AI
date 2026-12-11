import hashlib, hmac, os, secrets, sqlite3, time
from pathlib import Path
from contextvars import ContextVar
from contextlib import contextmanager
from fastapi import HTTPException, Request
from .sqlite_runtime import configure_connection, enable_wal
from .postgres_auth import (auth_backend_name, connect_auth_database, init_postgres_auth_schema,
                            is_integrity_error, postgres_auth_url)

DATA_DIR = Path(os.getenv("NEXUS_DATA_DIR", ".")).resolve()
AUTH_DB = Path(os.getenv("NEXUS_AUTH_DB", str(DATA_DIR / "nexus_auth.db"))).resolve()
SESSION_DAYS = int(os.getenv("NEXUS_SESSION_DAYS", "7"))
REGISTRATION_ENABLED = os.getenv("NEXUS_ALLOW_REGISTRATION", "true").lower() == "true"
current_user_id: ContextVar[str | None] = ContextVar("nexus_user_id", default=None)

@contextmanager
def _auth_conn():
    """Open an auth connection using PostgreSQL when configured, otherwise SQLite."""
    postgres_url = postgres_auth_url()
    if postgres_url:
        with connect_auth_database(postgres_url) as connection:
            yield connection
        return
    AUTH_DB.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(AUTH_DB, timeout=10)
    configure_connection(connection)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

def auth_database_status() -> dict:
    """Perform a minimal connection check and report the selected backend only."""
    with _auth_conn() as connection:
        connection.execute("SELECT 1")
    return {"backend": auth_backend_name(), "reachable": True}


def init_auth_db():
    if auth_backend_name() == "postgresql":
        with _auth_conn() as c:
            init_postgres_auth_schema(c)
        return
    with _auth_conn() as c:
        enable_wal(c)
        c.execute("""CREATE TABLE IF NOT EXISTS users(
            id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL, created_at INTEGER NOT NULL, disabled INTEGER NOT NULL DEFAULT 0
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS sessions(
            token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires_at INTEGER NOT NULL,
            created_at INTEGER NOT NULL, FOREIGN KEY(user_id) REFERENCES users(id)
        )""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions(expires_at)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)")
        c.execute("""CREATE TABLE IF NOT EXISTS auth_rate_limits(
            bucket TEXT PRIMARY KEY, window_started INTEGER NOT NULL,
            attempt_count INTEGER NOT NULL DEFAULT 0, blocked_until INTEGER NOT NULL DEFAULT 0,
            updated_at INTEGER NOT NULL
        )""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_auth_rate_updated ON auth_rate_limits(updated_at)")

def _password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return salt.hex() + "$" + derived.hex()

def _verify_password(password: str, encoded: str) -> bool:
    try:
        salt_hex, digest_hex = encoded.split("$", 1)
        candidate = _password_hash(password, bytes.fromhex(salt_hex)).split("$", 1)[1]
        return hmac.compare_digest(candidate, digest_hex)
    except Exception:
        return False

def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

def register_account(email: str, password: str):
    if not REGISTRATION_ENABLED:
        raise HTTPException(403, "Account registration is disabled.")
    email = email.strip().lower()
    if len(email) > 254 or not re_email(email):
        raise HTTPException(400, "Enter a valid email address.")
    if len(password) < 12 or len(password) > 256:
        raise HTTPException(400, "Password must be 12–256 characters.")
    user_id = secrets.token_urlsafe(18)
    try:
        with _auth_conn() as c:
            c.execute("INSERT INTO users(id,email,password_hash,created_at) VALUES(?,?,?,?)",
                      (user_id, email, _password_hash(password), int(time.time())))
    except Exception as exc:
        if isinstance(exc, sqlite3.IntegrityError) or is_integrity_error(exc):
            raise HTTPException(409, "An account with this email already exists.") from None
        raise
    return {"id": user_id, "email": email}

def login_account(email: str, password: str):
    with _auth_conn() as c:
        row = c.execute("SELECT * FROM users WHERE LOWER(email)=LOWER(?)", (email.strip(),)).fetchone()
    # Constant-cost dummy verification avoids a fast path for unknown emails.
    valid = _verify_password(password, row["password_hash"]) if row else _verify_password(
        password, "00" * 16 + "$" + "00" * 32)
    if not row or not valid or row["disabled"]:
        raise HTTPException(401, "Email or password is incorrect.")
    token = secrets.token_urlsafe(36)
    now = int(time.time())
    with _auth_conn() as c:
        c.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        c.execute("INSERT INTO sessions(token_hash,user_id,expires_at,created_at) VALUES(?,?,?,?)",
                  (_token_hash(token), row["id"], now + SESSION_DAYS * 86400, now))
    return token, {"id": row["id"], "email": row["email"], "expires_at": now + SESSION_DAYS * 86400}

def resolve_session(token: str | None):
    if not token:
        return None
    with _auth_conn() as c:
        row = c.execute("""SELECT u.id,u.email FROM sessions s JOIN users u ON u.id=s.user_id
                           WHERE s.token_hash=? AND s.expires_at>? AND u.disabled=0""",
                        (_token_hash(token), int(time.time()))).fetchone()
    return dict(row) if row else None

def revoke_session(token: str | None):
    if token:
        with _auth_conn() as c:
            c.execute("DELETE FROM sessions WHERE token_hash=?", (_token_hash(token),))


def list_user_sessions(user_id: str, current_token: str | None = None):
    """List only safe session metadata; never return bearer tokens or token hashes."""
    now = int(time.time())
    current_hash = _token_hash(current_token) if current_token else None
    with _auth_conn() as c:
        c.execute("DELETE FROM sessions WHERE expires_at<=?", (now,))
        rows = c.execute(
            "SELECT token_hash,created_at,expires_at FROM sessions WHERE user_id=? AND expires_at>? ORDER BY created_at DESC",
            (user_id, now),
        ).fetchall()
    return [{
        "created_at": int(row["created_at"]),
        "expires_at": int(row["expires_at"]),
        "current": bool(current_hash and hmac.compare_digest(row["token_hash"], current_hash)),
    } for row in rows]


def revoke_other_sessions(user_id: str, current_token: str | None = None) -> int:
    """Revoke every account session except the caller's current session."""
    now = int(time.time())
    current_hash = _token_hash(current_token) if current_token else None
    with _auth_conn() as c:
        c.execute("DELETE FROM sessions WHERE expires_at<=?", (now,))
        if current_hash:
            cur = c.execute("DELETE FROM sessions WHERE user_id=? AND token_hash<>?", (user_id, current_hash))
        else:
            cur = c.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
        return max(0, int(cur.rowcount))


def revoke_all_sessions(user_id: str):
    """Invalidate every active session for an account (for account-security events)."""
    with _auth_conn() as c:
        cur = c.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
        return int(cur.rowcount)


def prune_expired_sessions(now: int | None = None) -> int:
    """Remove expired session records without affecting active sessions."""
    now = int(time.time()) if now is None else int(now)
    with _auth_conn() as c:
        cur = c.execute("DELETE FROM sessions WHERE expires_at<=?", (now,))
        return int(cur.rowcount)


def check_login_rate_limit(identity: str, now: int | None = None, limit: int = 10, window_seconds: int = 900):
    """Persistently throttle repeated login attempts for a normalized identity bucket."""
    now = int(time.time()) if now is None else int(now)
    normalized = (identity or "unknown").strip().lower()[:400]
    bucket = hashlib.sha256(normalized.encode("utf-8", "replace")).hexdigest()
    with _auth_conn() as c:
        row = c.execute("SELECT * FROM auth_rate_limits WHERE bucket=?", (bucket,)).fetchone()
        if row and int(row["blocked_until"]) > now:
            return max(1, int(row["blocked_until"]) - now)
        if not row or now - int(row["window_started"]) >= window_seconds:
            c.execute("""INSERT INTO auth_rate_limits(bucket,window_started,attempt_count,blocked_until,updated_at)
                         VALUES(?,?,0,0,?) ON CONFLICT(bucket) DO UPDATE SET
                         window_started=excluded.window_started,attempt_count=0,blocked_until=0,updated_at=excluded.updated_at""",
                      (bucket, now, now))
        return 0


def record_login_attempt(identity: str, success: bool, now: int | None = None,
                         limit: int = 10, window_seconds: int = 900, block_seconds: int = 900):
    """Atomically count failed attempts; a successful login clears the bucket.

    The single UPSERT avoids a read-then-write lost-update race when several
    workers record failures for the same identity at the same time.
    """
    now = int(time.time()) if now is None else int(now)
    normalized = (identity or "unknown").strip().lower()[:400]
    bucket = hashlib.sha256(normalized.encode("utf-8", "replace")).hexdigest()
    with _auth_conn() as c:
        if success:
            c.execute("DELETE FROM auth_rate_limits WHERE bucket=?", (bucket,))
            return
        limit = max(1, int(limit))
        window_seconds = max(1, int(window_seconds))
        block_seconds = max(1, int(block_seconds))
        c.execute("""INSERT INTO auth_rate_limits
                     (bucket,window_started,attempt_count,blocked_until,updated_at)
                     VALUES(?,?,1,?,?)
                     ON CONFLICT(bucket) DO UPDATE SET
                     window_started=CASE
                       WHEN excluded.updated_at-auth_rate_limits.window_started>=? THEN excluded.window_started
                       ELSE auth_rate_limits.window_started END,
                     attempt_count=CASE
                       WHEN excluded.updated_at-auth_rate_limits.window_started>=? THEN 1
                       ELSE auth_rate_limits.attempt_count+1 END,
                     blocked_until=CASE
                       WHEN excluded.updated_at-auth_rate_limits.window_started>=? THEN
                         CASE WHEN 1>=? THEN excluded.updated_at+? ELSE 0 END
                       WHEN auth_rate_limits.attempt_count+1>=? THEN excluded.updated_at+?
                       ELSE 0 END,
                     updated_at=excluded.updated_at""",
                  (bucket, now, now + block_seconds if limit == 1 else 0, now,
                   window_seconds, window_seconds, window_seconds, limit, block_seconds,
                   limit, block_seconds))


def user_database_path(user_id: str) -> str:
    # IDs are generated server-side; still hash them before using as a filename.
    safe = hashlib.sha256(user_id.encode()).hexdigest()
    return str(DATA_DIR / "users" / safe / "nexus.db")

def re_email(value: str) -> bool:
    import re
    return bool(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value))

def require_user(request: Request):
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(401, "Sign in to access this workspace.")
    return user


def list_account_ids():
    with _auth_conn() as c:
        rows = c.execute("SELECT id FROM users WHERE disabled=0 ORDER BY created_at").fetchall()
    return [r["id"] for r in rows]
