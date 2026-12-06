"""SQLite storage shared by the two messaging protocols and the REST routes."""

import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

import bcrypt


DB_PATH = Path(__file__).resolve().parents[2] / "chat.sqlite3"


@contextmanager
def _connection():
    # Each call gets its own connection, so requests can use different threads.
    # The SQLite context commits on success and rolls back on failure.
    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        connection.row_factory = sqlite3.Row
        yield connection


def init_db() -> None:
    """Create missing tables without deleting previously saved data."""
    with _connection() as connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                password_hash TEXT NOT NULL,
                created_at INTEGER
            );
            CREATE TABLE IF NOT EXISTS tokens (
                token TEXT PRIMARY KEY,
                username TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                sender TEXT,
                recipient TEXT,
                chat_type TEXT,
                body TEXT,
                ts INTEGER,
                server_ts INTEGER
            );
            CREATE TABLE IF NOT EXISTS deliveries (
                message_id TEXT,
                recipient TEXT,
                acked INTEGER DEFAULT 0,
                PRIMARY KEY (message_id, recipient)
            );
            CREATE TABLE IF NOT EXISTS groups (
                id TEXT PRIMARY KEY,
                name TEXT,
                created_by TEXT
            );
            CREATE TABLE IF NOT EXISTS group_members (
                group_id TEXT,
                username TEXT,
                PRIMARY KEY (group_id, username)
            );
        """)


def create_user(username, password) -> bool:
    """Store a salted bcrypt hash. Return False if the username is taken."""
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValueError("Password must be at most 72 UTF-8 bytes.")
    password_hash = bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("ascii")
    with _connection() as connection:
        cursor = connection.execute(
            """INSERT INTO users (username, password_hash, created_at)
               VALUES (?, ?, ?) ON CONFLICT(username) DO NOTHING""",
            (username, password_hash, time.time_ns() // 1_000_000),
        )
        return cursor.rowcount == 1


def verify_user(username, password) -> bool:
    """Check the supplied password against the stored bcrypt hash."""
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        return False
    with _connection() as connection:
        row = connection.execute(
            "SELECT password_hash FROM users WHERE username = ?", (username,)
        ).fetchone()
    return row is not None and bcrypt.checkpw(
        password_bytes, row["password_hash"].encode("ascii")
    )


def create_token(username) -> str:
    token = secrets.token_hex(16)
    with _connection() as connection:
        connection.execute(
            "INSERT INTO tokens (token, username) VALUES (?, ?)", (token, username)
        )
    return token


def user_from_token(token) -> str | None:
    with _connection() as connection:
        row = connection.execute(
            "SELECT username FROM tokens WHERE token = ?", (token,)
        ).fetchone()
    return row["username"] if row else None


def save_message(msg: dict) -> bool:
    """Keep the original envelope when the sender retries the same ID."""
    with _connection() as connection:
        cursor = connection.execute(
            """INSERT INTO messages (id, sender, recipient, chat_type, body, ts, server_ts)
               VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO NOTHING""",
            (msg["id"], msg["from"], msg["to"], msg["chat_type"],
             msg["body"], msg["ts"], msg["server_ts"]),
        )
        return cursor.rowcount == 1


def add_delivery(message_id, recipient) -> None:
    """Add a pending delivery once, preserving any previous acknowledgement."""
    with _connection() as connection:
        connection.execute(
            """INSERT INTO deliveries (message_id, recipient) VALUES (?, ?)
               ON CONFLICT(message_id, recipient) DO NOTHING""",
            (message_id, recipient),
        )


def mark_acked(message_id, recipient) -> None:
    with _connection() as connection:
        connection.execute(
            "UPDATE deliveries SET acked = 1 WHERE message_id = ? AND recipient = ?",
            (message_id, recipient),
        )


def _chat_envelope(row: sqlite3.Row) -> dict:
    return {
        "type": "chat",
        "id": row["id"],
        "from": row["sender"],
        "to": row["recipient"],
        "chat_type": row["chat_type"],
        "body": row["body"],
        "ts": row["ts"],
        "server_ts": row["server_ts"],
    }


def get_unacked(username) -> list[dict]:
    with _connection() as connection:
        rows = connection.execute(
            """SELECT messages.*
               FROM deliveries
               JOIN messages ON messages.id = deliveries.message_id
               WHERE deliveries.recipient = ? AND deliveries.acked = 0
               ORDER BY messages.server_ts, messages.id""",
            (username,),
        )
        return [_chat_envelope(row) for row in rows]


def get_history(username) -> list[dict]:
    with _connection() as connection:
        rows = connection.execute(
            """SELECT * FROM messages
               WHERE (chat_type = 'direct' AND (sender = ? OR recipient = ?))
                  OR (chat_type = 'group' AND recipient IN (
                      SELECT group_id FROM group_members WHERE username = ?
                  ))
               ORDER BY server_ts, id""",
            (username, username, username),
        )
        return [_chat_envelope(row) for row in rows]


def create_group(name, members: list[str], creator) -> str:
    group_id = secrets.token_hex(16)
    # Keep the creator in the group and insert each username only once.
    usernames = dict.fromkeys([creator, *members])
    with _connection() as connection:
        connection.execute(
            "INSERT INTO groups (id, name, created_by) VALUES (?, ?, ?)",
            (group_id, name, creator),
        )
        connection.executemany(
            "INSERT INTO group_members (group_id, username) VALUES (?, ?)",
            [(group_id, username) for username in usernames],
        )
    return group_id


def _group_members(connection, group_id) -> list[str]:
    rows = connection.execute(
        "SELECT username FROM group_members WHERE group_id = ? ORDER BY username",
        (group_id,),
    )
    return [row["username"] for row in rows]


def get_group_members(group_id) -> list[str]:
    with _connection() as connection:
        return _group_members(connection, group_id)


def get_user_groups(username) -> list[dict]:
    with _connection() as connection:
        rows = connection.execute(
            """SELECT groups.id, groups.name
               FROM group_members
               JOIN groups ON groups.id = group_members.group_id
               WHERE group_members.username = ?
               ORDER BY groups.name, groups.id""",
            (username,),
        )
        return [
            {"id": row["id"], "name": row["name"],
             "members": _group_members(connection, row["id"])}
            for row in rows
        ]


def user_exists(username) -> bool:
    with _connection() as connection:
        row = connection.execute(
            "SELECT 1 FROM users WHERE username = ?", (username,)
        ).fetchone()
    return row is not None


def list_users() -> list[str]:
    with _connection() as connection:
        rows = connection.execute("SELECT username FROM users ORDER BY username")
        return [row["username"] for row in rows]
