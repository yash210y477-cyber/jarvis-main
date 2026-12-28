"""TiDB Cloud database support: settings, per-account tables and SQL."""

from memory import db


def test_tidb_is_off_without_a_host(monkeypatch):

    monkeypatch.delenv("TIDB_HOST", raising=False)

    assert db.tidb_enabled() is False


def test_tidb_settings_read_the_environment(monkeypatch):

    monkeypatch.setenv("TIDB_HOST", "gateway01.example.prod.aws.tidbcloud.com")
    monkeypatch.setenv("TIDB_PORT", "4000")
    monkeypatch.setenv("TIDB_USER", "abc.root")
    monkeypatch.setenv("TIDB_PASSWORD", "secret")
    monkeypatch.setenv("TIDB_DATABASE", "jarvis")

    assert db.tidb_enabled() is True

    cfg = db.tidb_settings()

    assert cfg["host"].startswith("gateway01")
    assert cfg["port"] == 4000
    assert cfg["user"] == "abc.root"
    assert cfg["database"] == "jarvis"
    assert cfg["ssl"] is True

    monkeypatch.setenv("TIDB_PORT", "not-a-number")

    assert db.tidb_settings()["port"] == 4000


def test_each_account_gets_its_own_tables():

    alice = db.table_prefix("alice_12345678")
    bob = db.table_prefix("bob_12345678")

    assert db.table_prefix("") == ""
    assert alice.startswith("u_") and alice.endswith("__")
    assert alice != bob
    assert db.table_prefix("alice_12345678") == alice


def test_sqlite_sql_becomes_tidb_sql():

    prefix = db.table_prefix("alice_12345678")

    sql = (
        "INSERT INTO profile (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value"
    )

    out = db.translate(sql, prefix)

    assert out == (
        f"INSERT INTO {prefix}profile (`key`, value) VALUES (%s, %s) "
        "ON DUPLICATE KEY UPDATE value = VALUES(value)"
    )

    out = db.translate(
        "INSERT OR IGNORE INTO profile (key, value) VALUES (?, '')", prefix
    )

    assert out == (
        f"INSERT IGNORE INTO {prefix}profile (`key`, value) VALUES (%s, '')"
    )

    # Joins and meta upserts also carry the account prefix.
    joined = db.translate(
        "SELECT c.id FROM chats c LEFT JOIN messages m ON m.chat_id = c.id",
        prefix,
    )

    assert f"{prefix}chats c" in joined
    assert f"{prefix}messages m" in joined


def test_schema_keeps_primary_key_and_uses_the_prefix():

    prefix = db.table_prefix("alice_12345678")

    statements = db.mysql_schema(prefix)

    joined = "\n".join(statements)

    for table in ("profile", "facts", "messages", "notes", "summaries", "meta", "chats"):
        assert f"CREATE TABLE IF NOT EXISTS {prefix}{table}" in joined

    quoted = db.translate(statements[6], prefix)

    # PRIMARY KEY stays untouched; the column `key` is quoted.
    assert "PRIMARY KEY" in quoted
    assert "`key` VARCHAR(191) PRIMARY KEY" in db.translate(statements[5], prefix)


def test_old_cloud_tables_get_missing_columns_added():

    prefix = db.table_prefix("alice_12345678")
    columns = {(table, column) for table, column, _ in db.CLOUD_COLUMNS}

    for needed in (("messages", "created_at"), ("messages", "chat_id"), ("chats", "updated_at")):
        assert needed in columns

    for table, column, rule in db.CLOUD_COLUMNS:

        sql = db.translate(f"ALTER TABLE {table} ADD COLUMN {column} {rule}", prefix)

        assert sql.startswith(f"ALTER TABLE {prefix}{table} ADD COLUMN {column} ")


def test_auth_tables_are_created_for_tidb_too():

    from auth import users

    joined = "\n".join(users.MYSQL_SCHEMA)

    assert "CREATE TABLE IF NOT EXISTS users" in joined
    assert "CREATE TABLE IF NOT EXISTS sessions" in joined
    assert "PRIMARY KEY" in joined
