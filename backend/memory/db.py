"""Database layer: TiDB Cloud (MySQL) when TIDB_HOST is set, else local SQLite.

The rest of the app uses a small SQLite-like interface: connect(), commit(),
execute(sql, params) and rows you can read with row["name"]. This module turns
SQLite SQL into MySQL SQL and gives each account its own set of tables.
"""

import hashlib
import os
import re
import threading

# Table names that hold one account's data.
TABLES = ("profile", "facts", "messages", "notes", "summaries", "meta", "chats")
# Columns added after the first cloud tables went live. An older account
# table gets these with ALTER TABLE on its next start.
CLOUD_COLUMNS = (
    ("profile", "value", "TEXT"),
    ("facts", "value", "TEXT NOT NULL"),
    ("messages", "created_at", "DOUBLE NOT NULL DEFAULT 0"),
    ("messages", "chat_id", "BIGINT NULL"),
    ("notes", "text", "TEXT NOT NULL"),
    ("summaries", "message_count", "BIGINT NOT NULL DEFAULT 0"),
    ("meta", "value", "TEXT NOT NULL"),
    ("chats", "title", "VARCHAR(191) NOT NULL DEFAULT ''"),
    ("chats", "created_at", "DOUBLE NOT NULL DEFAULT 0"),
    ("chats", "updated_at", "DOUBLE NOT NULL DEFAULT 0"),
)
_TABLE_RE = re.compile(r"\b(" + "|".join(TABLES) + r")\b")
_PLACEHOLDER = re.compile(r"\?")
_KEY_WORD = re.compile(
    r"(?<!PRIMARY )(?<!UNIQUE )(?<!FOREIGN )(?<!`)\bkey\b(?!`)",
    re.IGNORECASE,
)
_CONFLICT = re.compile(
    r"ON\s+CONFLICT\s*\([^)]*\)\s+DO\s+UPDATE\s+SET\s+(.+?)(?=\s*(?:WHERE|$))",
    re.IGNORECASE,
)

_SCHEMA_DONE = set()
_LOCAL = threading.local()


def tidb_enabled() -> bool:
    """True when TiDB Cloud connection details are configured."""

    return bool((os.getenv("TIDB_HOST") or "").strip())


def tidb_settings() -> dict:
    try:
        port = int((os.getenv("TIDB_PORT") or "4000").strip() or 4000)
    except ValueError:
        port = 4000

    ssl_flag = (os.getenv("TIDB_SSL") or "1").strip().lower()

    return {
        "host": (os.getenv("TIDB_HOST") or "").strip(),
        "port": port,
        "user": (os.getenv("TIDB_USER") or "").strip(),
        "password": os.getenv("TIDB_PASSWORD") or "",
        "database": (os.getenv("TIDB_DATABASE") or "jarvis").strip() or "jarvis",
        "ca": (os.getenv("TIDB_SSL_CA") or "").strip(),
        "ssl": ssl_flag not in ("0", "false", "no", "off"),
    }


def current_scope() -> str:
    """Private data scope of the current request ("" for the main account)."""

    from config.caller import user_scope

    return user_scope()


def table_prefix(scope: str) -> str:
    """Table name prefix for one account; empty for the main account."""

    if not scope:
        return ""

    digest = hashlib.sha1(scope.encode("utf-8")).hexdigest()[:8]

    return f"u_{digest}__"


def mark_schema(key) -> bool:
    """True the first time this schema key is seen (run CREATE TABLE once)."""

    if key in _SCHEMA_DONE:
        return False

    _SCHEMA_DONE.add(key)

    return True


def _conflict_update(match) -> str:
    updated = []

    for part in match.group(1).split(","):
        name, _, value = part.partition("=")

        value = value.strip()

        if value.lower().startswith("excluded."):
            value = f"VALUES({value.split('.', 1)[1]})"

        updated.append(f"{name.strip()} = {value}")

    return "ON DUPLICATE KEY UPDATE " + ", ".join(updated)


def translate(sql: str, prefix: str = "") -> str:
    """Turn one SQLite statement into a TiDB (MySQL) statement."""

    out = (sql or "").strip()

    out = re.sub(r"INSERT\s+OR\s+IGNORE", "INSERT IGNORE", out, flags=re.IGNORECASE)

    # `key` is a reserved word in MySQL.
    out = _KEY_WORD.sub("`key`", out)

    out = _CONFLICT.sub(_conflict_update, out)

    if prefix:
        out = _TABLE_RE.sub(lambda m: prefix + m.group(1), out)

    out = _PLACEHOLDER.sub("%s", out)

    return out


def mysql_schema(prefix: str) -> tuple:
    """Tables for one account in TiDB Cloud."""

    p = prefix

    tail = " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"

    return (
        f"CREATE TABLE IF NOT EXISTS {p}profile ("
        f"key VARCHAR(191) PRIMARY KEY, value TEXT){tail}",
        f"CREATE TABLE IF NOT EXISTS {p}facts ("
        f"key VARCHAR(191) PRIMARY KEY, value TEXT NOT NULL){tail}",
        f"CREATE TABLE IF NOT EXISTS {p}messages ("
        f"id BIGINT PRIMARY KEY AUTO_INCREMENT, role VARCHAR(32) NOT NULL, "
        f"text LONGTEXT NOT NULL, created_at DOUBLE NOT NULL DEFAULT 0, "
        f"chat_id BIGINT NULL){tail}",
        f"CREATE TABLE IF NOT EXISTS {p}notes ("
        f"id BIGINT PRIMARY KEY AUTO_INCREMENT, text TEXT NOT NULL){tail}",
        f"CREATE TABLE IF NOT EXISTS {p}summaries ("
        f"id BIGINT PRIMARY KEY AUTO_INCREMENT, summary TEXT NOT NULL, "
        f"message_count BIGINT NOT NULL DEFAULT 0){tail}",
        f"CREATE TABLE IF NOT EXISTS {p}meta ("
        f"key VARCHAR(191) PRIMARY KEY, value TEXT NOT NULL){tail}",
        f"CREATE TABLE IF NOT EXISTS {p}chats ("
        f"id BIGINT PRIMARY KEY AUTO_INCREMENT, "
        f"title VARCHAR(191) NOT NULL DEFAULT '', "
        f"created_at DOUBLE NOT NULL DEFAULT 0, "
        f"updated_at DOUBLE NOT NULL DEFAULT 0){tail}",
    )


class _Rows:
    """A tiny result for SHOW COLUMNS, shaped like the PRAGMA result."""

    rowcount = 0
    lastrowid = None

    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None


def _thread_connections() -> dict:
    pool = getattr(_LOCAL, "jarvis_db", None)

    if pool is None:
        pool = {}

        _LOCAL.jarvis_db = pool

    return pool


class MySQLConnection:
    """TiDB connection per worker thread, with SQLite-style execute()."""

    def __init__(self, prefix: str = ""):

        self.prefix = prefix

    def _connect(self):
        import pymysql
        from pymysql.cursors import DictCursor

        cfg = tidb_settings()

        if not re.match(r"^[A-Za-z0-9_]+$", cfg["database"]):
            raise ValueError("TIDB_DATABASE must use letters, numbers or _")

        options = {
            "host": cfg["host"],
            "port": cfg["port"],
            "user": cfg["user"],
            "password": cfg["password"],
            "charset": "utf8mb4",
            "cursorclass": DictCursor,
            "autocommit": False,
            "connect_timeout": 10,
            "read_timeout": 30,
            "write_timeout": 30,
        }

        if cfg["ssl"]:
            ssl = {"ssl_verify_cert": True, "ssl_verify_identity": True}

            if cfg["ca"]:
                ssl["ca"] = cfg["ca"]

            options["ssl"] = ssl

        conn = pymysql.connect(**options)

        with conn.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{cfg['database']}`")
            conn.commit()
            conn.select_db(cfg["database"])

        return conn

    def _connection(self):
        cfg = tidb_settings()

        key = (self.prefix, cfg["host"], cfg["port"], cfg["user"], cfg["database"])

        pool = _thread_connections()

        conn = pool.get(key)

        if conn is not None:
            try:
                conn.ping(reconnect=True)
                return conn
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass

                pool.pop(key, None)

        conn = self._connect()

        pool[key] = conn

        return conn

    def execute(self, sql: str, params=()):
        conn = self._connection()

        statement = (sql or "").strip()

        pragma = re.match(r"PRAGMA\s+table_info\((\w+)\)", statement, re.IGNORECASE)

        if pragma:
            table = self.prefix + pragma.group(1)

            with conn.cursor() as cursor:
                cursor.execute(f"SHOW COLUMNS FROM `{table}`")
                rows = [{"name": row["Field"]} for row in cursor.fetchall()]

            return _Rows(rows)

        cursor = conn.cursor()

        try:
            cursor.execute(translate(statement, self.prefix), params or ())
        except Exception:
            cursor.close()
            raise

        return cursor

    def commit(self):
        self._connection().commit()

    def close(self):
        cfg = tidb_settings()

        key = (self.prefix, cfg["host"], cfg["port"], cfg["user"], cfg["database"])

        conn = _thread_connections().pop(key, None)

        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def connect(prefix: str = "") -> MySQLConnection:
    """A TiDB connection for one table prefix ("" = main account / accounts)."""

    return MySQLConnection(prefix)
