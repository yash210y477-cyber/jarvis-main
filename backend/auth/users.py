"""Login accounts: password hashes, sessions and the data scope of each user.

Passwords are stored only as salted PBKDF2 hashes. Sessions are random tokens
kept in the same SQLite folder as the other JARVIS data.
"""

import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from pathlib import Path

from memory import db
from memory.storage import data_dir


# A login lasts 48 hours. After that the user must log in again.
SESSION_DAYS = 2
PBKDF2_ROUNDS = 200_000

# 2-30 characters: letters, numbers, space, dot, underscore, hyphen.
USERNAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{1,29}$")

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS users ("
    "username TEXT PRIMARY KEY COLLATE NOCASE, "
    "salt TEXT NOT NULL, "
    "password_hash TEXT NOT NULL, "
    "created_at REAL NOT NULL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS sessions ("
    "token TEXT PRIMARY KEY, "
    "username TEXT NOT NULL, "
    "scope TEXT NOT NULL DEFAULT '', "
    "expires_at REAL NOT NULL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS recovery ("
    "username TEXT PRIMARY KEY COLLATE NOCASE, "
    "salt TEXT NOT NULL, "
    "code_hash TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS device_paused ("
    "scope TEXT PRIMARY KEY, "
    "paused INTEGER NOT NULL DEFAULT 0)",
)

MYSQL_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS users ("
    "username VARCHAR(64) PRIMARY KEY, "
    "salt VARCHAR(64) NOT NULL, "
    "password_hash VARCHAR(128) NOT NULL, "
    "created_at DOUBLE NOT NULL DEFAULT 0) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4",
    "CREATE TABLE IF NOT EXISTS sessions ("
    "token VARCHAR(128) PRIMARY KEY, "
    "username VARCHAR(64) NOT NULL, "
    "scope VARCHAR(128) NOT NULL DEFAULT '', "
    "expires_at DOUBLE NOT NULL DEFAULT 0) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4",
    "CREATE TABLE IF NOT EXISTS recovery ("
    "username VARCHAR(64) PRIMARY KEY, "
    "salt VARCHAR(64) NOT NULL, "
    "code_hash VARCHAR(128) NOT NULL) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4",
    "CREATE TABLE IF NOT EXISTS device_paused ("
    "scope VARCHAR(128) PRIMARY KEY, "
    "paused INT NOT NULL DEFAULT 0) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4",
)


def _connection():
    """Accounts live in TiDB Cloud when configured, else in local SQLite."""

    if db.tidb_enabled():

        cfg = db.tidb_settings()

        conn = db.connect("")

        if db.mark_schema(("auth", cfg["host"], cfg["database"])):

            for statement in MYSQL_SCHEMA:

                conn.execute(statement)

            conn.commit()

        return conn

    folder = Path(data_dir())
    folder.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(folder / "auth.db"), timeout=10)
    conn.row_factory = sqlite3.Row
    for statement in SCHEMA:
        conn.execute(statement)
    conn.commit()
    return conn


def user_exists(username: str) -> bool:
    username = clean_username(username)

    conn = _connection()

    try:
        row = conn.execute(
            "SELECT username FROM users WHERE username = ?",
            (username,),
        ).fetchone()
    finally:
        conn.close()

    return bool(row)


def clean_username(name) -> str:
    return " ".join(str(name or "").split())[:30]


def valid_username(name: str) -> bool:
    return bool(USERNAME.match(name or ""))


def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256",
        (password or "").encode("utf-8"),
        bytes.fromhex(salt),
        PBKDF2_ROUNDS,
    ).hex()


def new_recovery_code() -> str:
    """One recovery code shown at signup, like ABCD-1234."""

    raw = secrets.token_hex(4).upper()

    return f"{raw[:4]}-{raw[4:]}"


def _save_recovery(conn, username: str, code: str) -> None:
    """Keep only a salted hash of the recovery code, never the code itself."""

    salt = secrets.token_hex(16)
    conn.execute("DELETE FROM recovery WHERE username = ?", (username,))
    conn.execute(
        "INSERT INTO recovery (username, salt, code_hash) VALUES (?, ?, ?)",
        (username, salt, _hash(code, salt)),
    )


def device_token(username: str, scope: str, secret: str) -> str:
    """Short-lived-free device key for one account, made from the server secret.

    The Windows setup script uses this instead of the user's password, so the
    password never has to be saved on the PC.
    """

    if not secret:
        return ""

    message = f"jarvis-device:{scope or ''}:{clean_username(username)}".encode("utf-8")

    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()[:40]


def scope_for(username: str) -> str:
    """A safe folder name that holds one member's private data."""

    lower = (username or "").lower()

    base = re.sub(r"[^a-z0-9]+", "_", lower).strip("_")[:20] or "user"

    digest = hashlib.sha1(lower.encode("utf-8")).hexdigest()[:8]

    return f"{base}_{digest}"


def create_user(username: str, password: str) -> dict:
    username = clean_username(username)

    if not valid_username(username):
        return {
            "success": False,
            "error": "Username must be 2-30 characters. Use letters, numbers, space, . _ -",
        }

    if len(password or "") < 6:
        return {"success": False, "error": "Password must be at least 6 characters."}

    salt = secrets.token_hex(16)

    conn = _connection()
    error = None

    code = new_recovery_code()

    try:
        conn.execute(
            "INSERT INTO users (username, salt, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (username, salt, _hash(password, salt), time.time()),
        )
        _save_recovery(conn, username, code)
        conn.commit()
    except Exception as exc:
        error = exc
    finally:
        conn.close()

    if error is not None:
        if user_exists(username):
            return {"success": False, "error": "That username is already taken."}
        raise error

    return {"success": True, "username": username, "recovery": code}


def reset_password(username: str, recovery: str, new_password: str, owner_ok: bool = False) -> dict:
    """Set a new password with the recovery code (or the owner password).

    A new recovery code is issued and every old session is signed out.
    """

    username = clean_username(username)
    code = "".join(str(recovery or "").split()).upper()

    if not username or not code:
        return {"success": False, "error": "Enter your username and recovery code."}

    if len(new_password or "") < 6:
        return {"success": False, "error": "New password must be at least 6 characters."}

    conn = _connection()

    try:
        if owner_ok:
            row = conn.execute(
                "SELECT username FROM users WHERE username = ?",
                (username,),
            ).fetchone()

            if not row:
                return {"success": False, "error": "No member account with that username."}
        else:
            row = conn.execute(
                "SELECT salt, code_hash FROM recovery WHERE username = ?",
                (username,),
            ).fetchone()

            if not row or not hmac.compare_digest(_hash(code, row["salt"]), row["code_hash"]):
                return {"success": False, "error": "Wrong username or recovery code."}

        salt = secrets.token_hex(16)
        conn.execute(
            "UPDATE users SET salt = ?, password_hash = ? WHERE username = ?",
            (salt, _hash(new_password, salt), username),
        )

        new_code = new_recovery_code()
        _save_recovery(conn, username, new_code)
        conn.execute("DELETE FROM sessions WHERE username = ?", (username,))
        conn.commit()

        return {"success": True, "username": username, "recovery": new_code}
    finally:
        conn.close()


def set_password(username: str, password: str) -> bool:
    """Replace a member's password with a new salted hash."""

    username = clean_username(username)

    salt = secrets.token_hex(16)

    conn = _connection()

    try:
        cursor = conn.execute(
            "UPDATE users SET salt = ?, password_hash = ? WHERE username = ?",
            (salt, _hash(password, salt), username),
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def drop_other_sessions(username: str, keep_token: str) -> None:
    """Sign out every other device after a password change."""

    username = clean_username(username)

    conn = _connection()

    try:
        conn.execute(
            "DELETE FROM sessions WHERE username = ? AND token != ?",
            (username, keep_token or ""),
        )
        conn.commit()
    finally:
        conn.close()


def verify_user(username: str, password: str) -> bool:
    username = clean_username(username)

    conn = _connection()

    try:
        row = conn.execute(
            "SELECT salt, password_hash FROM users WHERE username = ?",
            (username,),
        ).fetchone()
    finally:
        conn.close()

    if not row:
        return False

    return hmac.compare_digest(_hash(password, row["salt"]), row["password_hash"])


def set_device_paused(scope: str, paused: bool) -> None:
    """Save the website pause switch for one account's PC agent."""

    key = scope or ""

    conn = _connection()

    try:
        if paused:
            conn.execute(
                "INSERT INTO device_paused (scope, paused) VALUES (?, 1) "
                "ON CONFLICT(scope) DO UPDATE SET paused = 1",
                (key,),
            )
        else:
            conn.execute("DELETE FROM device_paused WHERE scope = ?", (key,))
        conn.commit()
    finally:
        conn.close()


def device_paused(scope: str) -> bool:
    """True while the website has paused this account's PC agent."""

    conn = _connection()

    try:
        row = conn.execute(
            "SELECT paused FROM device_paused WHERE scope = ?",
            (scope or "",),
        ).fetchone()
    finally:
        conn.close()

    return bool(row and row["paused"])


def create_session(username: str, scope: str = "") -> str:
    token = secrets.token_urlsafe(32)

    now = time.time()

    conn = _connection()

    try:
        # Drop expired sessions and old sessions longer than the 48-hour limit.
        conn.execute(
            "DELETE FROM sessions WHERE expires_at < ? OR expires_at > ?",
            (now, now + SESSION_DAYS * 86400),
        )
        conn.execute(
            "INSERT INTO sessions (token, username, scope, expires_at) VALUES (?, ?, ?, ?)",
            (token, username, scope, now + SESSION_DAYS * 86400),
        )
        conn.commit()
    finally:
        conn.close()

    return token


def session_identity(token: str):
    """(username, scope) for a live session token, or None."""

    if not token:
        return None

    conn = _connection()

    try:
        row = conn.execute(
            "SELECT username, scope, expires_at FROM sessions WHERE token = ?",
            (token,),
        ).fetchone()

        if not row:
            return None

        if row["expires_at"] < time.time():
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            conn.commit()
            return None

        return row["username"], row["scope"]
    finally:
        conn.close()


def delete_session(token: str) -> None:
    if not token:
        return

    conn = _connection()

    try:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
    finally:
        conn.close()
