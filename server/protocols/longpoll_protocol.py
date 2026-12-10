




from __future__ import annotations

import asyncio
import json
import time

from fastapi import APIRouter, Request
from fastapi.responses import Response

from server.config import POLL_HOLD_S
from server.core import router as chat_router
from server.core.connection_manager import Session
from server.core.storage import db

router = APIRouter()

REDELIVER_AFTER_S = 4        # re-send a chat in the next poll if not acked by then
MAX_BATCH = 100              # most envelopes returned by one poll

# token -> current long-polling session of that login
_sessions: dict[str, "LongPollSession"] = {}


class LongPollSession(Session):
    """A Session whose send() puts the message in a queue for the next poll."""

    def __init__(self, username: str, token: str):
        super().__init__(username, transport="longpoll")
        self.token = token
        self.queue: asyncio.Queue = asyncio.Queue()
        self.in_flight: dict[str, tuple[dict, float]] = {}   # id -> (chat, time handed out)
        self.closed = False

    async def send(self, envelope: dict) -> None:
        if self.closed:
            raise RuntimeError("long-polling session is closed")
        self.queue.put_nowait(envelope)

    async def close(self) -> None:
        self.closed = True
        if _sessions.get(self.token) is self:
            del _sessions[self.token]
        self.queue.put_nowait(None)          # wake up a waiting poll so it returns


def _json_response(data, status_code: int = 200) -> Response:
    """JSON with real UTF-8 characters (Arabic stays readable)."""
    return Response(content=json.dumps(data, ensure_ascii=False),
                    media_type="application/json; charset=utf-8",
                    status_code=status_code)


async def _get_session(token: str) -> LongPollSession | None:
    """
    Find the session of this login, or start a new one.
    Starting one = on_connect: online list, presence, and OFFLINE SYNC
    (every unacked message is put in the queue for the first poll).
    """
    username = db.user_from_token(token) if token else None
    if not username:
        return None
    session = _sessions.get(token)
    if session is not None and not session.closed:
        return session
    session = LongPollSession(username, token)
    _sessions[token] = session
    await chat_router.on_connect(session)
    return session


@router.post("/lp/send")
async def lp_send(request: Request, token: str = ""):
    """The phone sends one envelope (chat / ack / pong)."""
    session = await _get_session(token)
    if session is None:
        return _json_response({"error": "invalid token"}, 401)
    session.touch()

    try:
        envelope = await request.json()
    except Exception:
        return _json_response({"error": "invalid JSON"}, 400)

    if isinstance(envelope, dict) and envelope.get("type") == "ack":
        session.in_flight.pop(envelope.get("id"), None)     # delivered, stop re-sending

    await chat_router.handle_incoming(session, envelope)
    # Replies such as "sent" go into the queue and arrive with the next poll.
    return _json_response({"ok": True})


@router.get("/lp/poll")
async def lp_poll(token: str = ""):
    """Hold the request up to POLL_HOLD_S, then return a list of envelopes (or [])."""
    session = await _get_session(token)
    if session is None:
        return _json_response({"error": "invalid token"}, 401)
    session.touch()

    batch: list[dict] = []

    # 1. Chats handed out earlier but never acked -> include them again
    now = time.time()
    for msg_id, (chat, handed_out) in list(session.in_flight.items()):
        if now - handed_out > REDELIVER_AFTER_S:
            batch.append(chat)
            session.in_flight[msg_id] = (chat, now)

    # 2. Wait for new messages (only if we have nothing to return yet)
    if not batch:
        try:
            first = await asyncio.wait_for(session.queue.get(), POLL_HOLD_S)
        except asyncio.TimeoutError:
            first = None
        if first is not None:
            batch.append(first)

    # 3. Take everything else already waiting, without waiting more
    while len(batch) < MAX_BATCH and not session.queue.empty():
        item = session.queue.get_nowait()
        if item is not None:
            batch.append(item)

    # 4. Remember chats until the phone acks them
    now = time.time()
    for envelope in batch:
        if envelope.get("type") == "chat" and envelope["id"] not in session.in_flight:
            session.in_flight[envelope["id"]] = (envelope, now)

    session.touch()
    return _json_response(batch)
