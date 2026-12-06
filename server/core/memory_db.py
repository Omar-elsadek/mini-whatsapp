"""
memory_db.py — TEMPORARY in-memory stand-in for the real database.

Owner: Person 1
Spec: docs/PROJECT_SPEC.md (section 5.5)

Why this file exists:
  Person 4 is building the real SQLite database in server/db/database.py.
  Until it is ready, this file offers the SAME function names, but keeps
  everything in Python lists/dicts (so data is lost when the server restarts).
  When database.py is ready, the router switches with a one-line import change
  and nothing else needs to change.

Testing shortcut:
  user_from_token("ali") returns "ali" if "ali" is not a real token,
  so you can connect with  ws://<ip>:8000/ws?token=ali  without logging in.
"""

from __future__ import annotations

import secrets
import time

# ----- "tables" -------------------------------------------------------------
_users: dict[str, str] = {}               # username -> password (plain, TEST ONLY)
_tokens: dict[str, str] = {}              # token -> username
_messages: dict[str, dict] = {}           # message id -> message envelope
_deliveries: dict[tuple[str, str], bool] = {}   # (message_id, recipient) -> acked?
_groups: dict[str, dict] = {}             # group id -> {"id", "name", "members"}


def init_db() -> None:
    """Nothing to create for the in-memory version."""
    pass


# ----- users & tokens ---------------------------------------------------------
def create_user(username: str, password: str) -> bool:
    if username in _users:
        return False
    _users[username] = password
    return True


def verify_user(username: str, password: str) -> bool:
    return _users.get(username) == password


def create_token(username: str) -> str:
    token = secrets.token_hex(16)         # random 32-character string
    _tokens[token] = username
    return token


def user_from_token(token: str) -> str | None:
    if token in _tokens:
        return _tokens[token]
    return token or None                  # TEST SHORTCUT: the token is the username


def user_exists(username: str) -> bool:
    return username in _users


def list_users() -> list[str]:
    return sorted(_users.keys())


# ----- messages & deliveries -------------------------------------------------
def save_message(msg: dict) -> bool:
    """Store a message. Returns False if a message with this id already exists."""
    if msg["id"] in _messages:
        return False
    _messages[msg["id"]] = dict(msg)      # store a copy
    return True


def add_delivery(message_id: str, recipient: str) -> None:
    """Remember that `recipient` must receive this message (not acked yet)."""
    _deliveries.setdefault((message_id, recipient), False)


def mark_acked(message_id: str, recipient: str) -> None:
    """The recipient confirmed it received the message."""
    if (message_id, recipient) in _deliveries:
        _deliveries[(message_id, recipient)] = True


def get_unacked(username: str) -> list[dict]:
    """Every message this user still has not acknowledged, oldest first."""
    pending = [_messages[mid] for (mid, rcpt), acked in _deliveries.items()
               if rcpt == username and not acked]
    return sorted(pending, key=lambda m: m["server_ts"])


def get_history(username: str) -> list[dict]:
    """All direct messages to/from the user + messages of the user's groups."""
    my_groups = {g["id"] for g in get_user_groups(username)}
    result = [m for m in _messages.values()
              if (m["chat_type"] == "direct" and username in (m["from"], m["to"]))
              or (m["chat_type"] == "group" and m["to"] in my_groups)]
    return sorted(result, key=lambda m: m["server_ts"])


# ----- groups ---------------------------------------------------------------
def create_group(name: str, members: list[str], creator: str) -> str:
    group_id = "g-" + secrets.token_hex(4)
    all_members = sorted(set(members) | {creator})   # creator is always a member
    _groups[group_id] = {"id": group_id, "name": name, "members": all_members}
    return group_id


def get_group_members(group_id: str) -> list[str]:
    group = _groups.get(group_id)
    return list(group["members"]) if group else []


def get_user_groups(username: str) -> list[dict]:
    return [g for g in _groups.values() if username in g["members"]]