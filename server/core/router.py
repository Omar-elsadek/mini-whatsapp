"""
router.py — The core of the chat: receives, stores and delivers messages.

Owner: Person 1
Spec: docs/PROJECT_SPEC.md (sections 4 and 5)

Both protocols (WebSocket and long-polling) call the same three functions:
    on_connect(session)               a device connected
    handle_incoming(session, env)     a device sent us a message (a dict)
    on_disconnect(session)            a device disconnected / died

Reliability design (how we get NO LOSS and NO DUPLICATES):
  1. Every chat message has a unique "id" created by the sender's phone.
  2. The server saves it. If that id was already saved, it is a re-send:
     we do NOT save or deliver it again (no duplicates).
  3. The server replies "sent" to the sender. Until the sender gets "sent",
     it keeps re-sending the same message (no loss between sender and server).
  4. For every recipient we store a "delivery" that is not acked yet.
  5. The recipient's phone replies "ack" when it has the message.
     Only then is the delivery marked as done.
  6. When a device (re)connects, we send it every message it has not acked yet
     (offline sync + no loss between server and recipient).
"""

from __future__ import annotations

import json
import time

from server.core.connection_manager import Session, manager
from server.core.storage import db

# Metrics are written by Person 2. Until their module is ready, metric calls
# simply do nothing, so the router never crashes because of metrics.
try:
    from server.metrics import metrics
except ImportError:
    metrics = None

MAX_BODY_LENGTH = 5000          # characters; protects the server from huge messages

# message id -> server_ts, used to measure delivery latency when acks arrive
_server_ts_of: dict[str, int] = {}


# =============================================================================
# Small helpers
# =============================================================================

def now_ms() -> int:
    """Current time in milliseconds (the unit used by ts / server_ts)."""
    return int(time.time() * 1000)


def _metric(name: str, *args) -> None:
    """Call metrics.<name>(*args) if that function exists. Never raises."""
    func = getattr(metrics, name, None)
    if func is None:
        return
    try:
        func(*args)
    except Exception as e:
        print(f"[router] metrics.{name} failed: {e}")


async def safe_send(session: Session, envelope: dict) -> bool:
    """
    Send to one device without ever crashing the server.
    If sending fails, that device is broken -> remove it and continue.
    Returns True if the send worked.
    """
    try:
        await session.send(envelope)
        return True
    except Exception as e:
        print(f"[router] send to {session} failed ({e}); dropping it")
        await on_disconnect(session)
        return False


async def send_to_user(username: str, envelope: dict) -> None:
    """Send a message to every open device of one user (may be zero devices)."""
    for session in manager.get_sessions(username):
        await safe_send(session, envelope)


async def send_error(session: Session, text: str) -> None:
    """Tell a device its request was wrong (instead of crashing)."""
    await safe_send(session, {"type": "error", "message": text})


async def broadcast_presence() -> None:
    """Tell every connected device who is online right now."""
    envelope = {"type": "presence", "online": manager.online_users()}
    for session in manager.all_sessions():
        await safe_send(session, envelope)


# =============================================================================
# Connect / disconnect
# =============================================================================

async def on_connect(session: Session) -> None:
    """
    A device just connected:
      1. register it as online
      2. tell everyone the new online list
      3. OFFLINE SYNC: send it every message it has not acknowledged yet
    """
    manager.add_session(session)
    _metric("record_connect", session.transport)
    print(f"[router] connected: {session}")

    await broadcast_presence()

    for msg in db.get_unacked(session.username):
        await safe_send(session, msg)


async def on_disconnect(session: Session) -> None:
    """
    A device disconnected (closed tab, airplane mode found by heartbeat, send error).
    May be called more than once for the same session; cleanup runs only once.
    """
    if not manager.remove_session(session):
        return                                  # already removed earlier

    _metric("record_disconnect", session.transport)
    print(f"[router] disconnected: {session}")

    try:
        await session.close()
    except Exception:
        pass                                    # it is probably already closed

    await broadcast_presence()


# =============================================================================
# Incoming messages
# =============================================================================

async def handle_incoming(session: Session, envelope: dict) -> None:
    """Entry point for EVERY message a device sends, on either protocol."""
    session.touch()                             # the device is alive

    if not isinstance(envelope, dict):
        await send_error(session, "message must be a JSON object")
        return

    msg_type = envelope.get("type")

    if msg_type == "chat":
        await _handle_chat(session, envelope)
    elif msg_type == "ack":
        _handle_ack(session, envelope)
    elif msg_type == "pong":
        pass                                    # touch() above already updated last_seen
    else:
        await send_error(session, f"unknown message type: {msg_type!r}")


def _validate_chat(sender: str, env: dict) -> str | None:
    """Check a chat message. Returns an error text, or None if it is valid."""
    if not isinstance(env.get("id"), str) or not env["id"]:
        return "chat needs a non-empty string 'id'"
    if not isinstance(env.get("to"), str) or not env["to"]:
        return "chat needs a non-empty string 'to'"
    if env.get("chat_type") not in ("direct", "group"):
        return "chat_type must be 'direct' or 'group'"
    if not isinstance(env.get("body"), str) or env["body"] == "":
        return "chat needs a non-empty string 'body'"
    if len(env["body"]) > MAX_BODY_LENGTH:
        return f"body is longer than {MAX_BODY_LENGTH} characters"
    if env["chat_type"] == "group" and sender not in db.get_group_members(env["to"]):
        return "you are not a member of this group"
    return None


async def _handle_chat(session: Session, env: dict) -> None:
    sender = session.username

    error = _validate_chat(sender, env)
    if error:
        await send_error(session, error)
        return

    # Build the message ourselves: only known fields are kept, the body is
    # copied exactly as received, and "from" is the REAL logged-in user.
    msg = {
        "type": "chat",
        "id": env["id"],
        "from": sender,
        "to": env["to"],
        "chat_type": env["chat_type"],
        "body": env["body"],
        "ts": env["ts"] if isinstance(env.get("ts"), int) else now_ms(),
        "server_ts": now_ms(),
    }

    is_new = db.save_message(msg)

    if not is_new:
        # DUPLICATE: the sender re-sent because it missed our "sent" reply.
        # Confirm again so it stops re-sending, but do NOT deliver it again.
        await safe_send(session, {"type": "sent", "id": msg["id"],
                                  "server_ts": _server_ts_of.get(msg["id"])})
        return

    # Who must receive it?
    if msg["chat_type"] == "direct":
        recipients = [msg["to"]]
    else:
        recipients = [m for m in db.get_group_members(msg["to"]) if m != sender]

    # Remember every pending delivery BEFORE sending, so if a phone is offline
    # (or the send fails) the message waits safely for the next connect.
    for user in recipients:
        db.add_delivery(msg["id"], user)

    _remember_server_ts(msg["id"], msg["server_ts"])
    _metric("record_message", len(json.dumps(msg, ensure_ascii=False).encode("utf-8")))

    # 1) confirm to the sender, 2) push to every online device of each recipient
    await safe_send(session, {"type": "sent", "id": msg["id"],
                              "server_ts": msg["server_ts"]})
    for user in recipients:
        await send_to_user(user, msg)


def _handle_ack(session: Session, env: dict) -> None:
    """The device confirms it received message env['id']."""
    message_id = env.get("id")
    if not isinstance(message_id, str):
        return
    db.mark_acked(message_id, session.username)

    server_ts = _server_ts_of.get(message_id)
    if server_ts is not None:
        _metric("record_latency", now_ms() - server_ts)   # store -> ack, server clock


def _remember_server_ts(message_id: str, server_ts: int) -> None:
    """Keep server_ts per message for latency; forget old ones so memory stays small."""
    if len(_server_ts_of) > 10_000:
        _server_ts_of.clear()
    _server_ts_of[message_id] = server_ts
