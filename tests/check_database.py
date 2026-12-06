"""
check_database.py — Checks that the database chosen in config.py works the way
the router expects (same function names, same behaviour).

Run from the repo root:
    python -m tests.check_database

It uses a temporary database file when possible, and random names, so it is safe to run many times.
"""

import secrets
import tempfile
from pathlib import Path

from server.config import USE_MEMORY_DB
from server.core.storage import db

print("Testing:", "memory_db (test version)" if USE_MEMORY_DB else "server/db/database.py (real)")

REQUIRED = ["init_db", "create_user", "verify_user", "create_token", "user_from_token",
            "save_message", "add_delivery", "mark_acked", "get_unacked", "get_history",
            "create_group", "get_group_members", "get_user_groups", "user_exists", "list_users"]

missing = [name for name in REQUIRED if not hasattr(db, name)]
if missing:
    print("MISSING FUNCTIONS:", missing)
    raise SystemExit(1)
print("All required functions exist")

passed = 0
failed = 0


def check(description, condition):
    global passed, failed
    if condition:
        passed += 1
        print("  OK   ", description)
    else:
        failed += 1
        print("  FAIL ", description)


# Use a throwaway database file so the real chat.db is not touched
# (works if database.py keeps its path in a DB_PATH variable).
if hasattr(db, "DB_PATH"):
    db.DB_PATH = Path(tempfile.mkdtemp()) / "check.sqlite3"
    print("Using temporary database:", db.DB_PATH)

db.init_db()
suffix = secrets.token_hex(3)                     # random, so names never clash
a, b, c = f"testa_{suffix}", f"testb_{suffix}", f"testc_{suffix}"

# ---- users & tokens
check("create_user works", db.create_user(a, "pass123") is True)
check("create_user rejects a taken name", db.create_user(a, "other") is False)
db.create_user(b, "pass123")
db.create_user(c, "pass123")
check("verify_user accepts the right password", db.verify_user(a, "pass123") is True)
check("verify_user rejects a wrong password", db.verify_user(a, "wrong") is False)
check("user_exists", db.user_exists(a) and not db.user_exists("nobody_" + suffix))
check("list_users contains the new user", a in db.list_users())
token = db.create_token(a)
check("create_token returns a string", isinstance(token, str) and len(token) > 0)
check("user_from_token finds the user", db.user_from_token(token) == a)
check("user_from_token rejects a fake token (no test shortcut)",
      USE_MEMORY_DB or db.user_from_token("fake_" + suffix) is None)

# ---- messages, deliveries, acks
body = 'Quotes "x" | {braces} \\ backslash \\n \\t مرحبا\nsecond line'
msg = {"type": "chat", "id": "msg_" + suffix, "from": a, "to": b, "chat_type": "direct",
       "body": body, "ts": 1000, "server_ts": 2000}
check("save_message accepts a new message", db.save_message(msg) is True)
check("save_message rejects the same id again", db.save_message(msg) is False)
db.add_delivery(msg["id"], b)
pending = db.get_unacked(b)
check("get_unacked returns the waiting message", [m["id"] for m in pending] == [msg["id"]])
check("message comes back with the body unchanged", pending and pending[0]["body"] == body)
check("message comes back with all fields",
      pending and all(k in pending[0] for k in ("id", "from", "to", "chat_type", "body", "ts", "server_ts")))
db.mark_acked(msg["id"], b)
check("after mark_acked nothing is waiting", db.get_unacked(b) == [])
check("get_history has the message for the sender", msg["id"] in [m["id"] for m in db.get_history(a)])
check("get_history has the message for the recipient", msg["id"] in [m["id"] for m in db.get_history(b)])

# ---- groups
group_id = db.create_group("test group", [b, c], a)
check("create_group returns an id", isinstance(group_id, str) and len(group_id) > 0)
check("creator is a group member", a in db.get_group_members(group_id))
check("all members are in the group", set(db.get_group_members(group_id)) == {a, b, c})
check("get_user_groups finds the group", group_id in [g["id"] for g in db.get_user_groups(c)])
gmsg = {"type": "chat", "id": "gmsg_" + suffix, "from": a, "to": group_id, "chat_type": "group",
        "body": "group hi", "ts": 3000, "server_ts": 4000}
db.save_message(gmsg)
db.add_delivery(gmsg["id"], c)
check("group message waits for an offline member", gmsg["id"] in [m["id"] for m in db.get_unacked(c)])
check("group message is in the member's history", gmsg["id"] in [m["id"] for m in db.get_history(c)])

print(f"\n{passed} passed, {failed} failed")
if failed == 0:
    print("The database matches what the router expects.")