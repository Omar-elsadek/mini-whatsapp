"""
websocket_protocol.py — Protocol A: chat over a WebSocket.

Owner: Person 1
Spec: docs/PROJECT_SPEC.md (section 5.2)

How it works:
  - A phone opens ONE connection to  ws://<laptop-ip>:8000/ws?token=<token>
    and keeps it open for the whole session.
  - Both sides can send at any time over that connection (full-duplex),
    so the server can PUSH new messages instantly - no polling needed.
  - Every WebSocket message (a "frame") carries exactly ONE JSON envelope.
    WebSocket frames have their own length, so two messages are never
    merged or split - this is our message framing.
  - All chat logic lives in core/router.py. This file only:
      1. checks who is connecting (token)
      2. converts text <-> JSON
      3. tells the router when the phone connects, sends something, or leaves
"""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from server.core import router as chat_router
from server.core.connection_manager import Session
from server.core.storage import db

router = APIRouter()           # main.py plugs this into the app

SEND_TIMEOUT_S = 5             # never wait longer than this for one phone


class WebSocketSession(Session):
    """A Session whose send() pushes the message down an open WebSocket."""

    def __init__(self, username: str, websocket: WebSocket):
        super().__init__(username, transport="ws")
        self.websocket = websocket
        # Only one send at a time on the same socket, so two messages that
        # are sent at the same moment can never get mixed together.
        self._send_lock = asyncio.Lock()

    async def send(self, envelope: dict) -> None:
        # ensure_ascii=False keeps Arabic as real characters (smaller, readable).
        text = json.dumps(envelope, ensure_ascii=False)
        async with self._send_lock:
            # A stuck phone must not block the server: give up after 5 s.
            # If it times out, an exception is raised and the router drops it.
            await asyncio.wait_for(self.websocket.send_text(text), SEND_TIMEOUT_S)

    async def close(self) -> None:
        try:
            await self.websocket.close()
        except Exception:
            pass                       # already closed - nothing to do


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = ""):
    """
    One copy of this function runs for EACH connected phone.
    It spends most of its time paused at `await websocket.receive_text()`,
    which lets the server serve all the other phones meanwhile.
    """
    # 1. Who is this? (the token comes from the URL: /ws?token=...)
    username = db.user_from_token(token)
    await websocket.accept()
    if not username:
        # 4001 = our own "not logged in" code; the page can send the user to login
        await websocket.close(code=4001)
        return

    # 2. Register the phone: online list, presence, offline sync
    session = WebSocketSession(username, websocket)
    await chat_router.on_connect(session)

    # 3. Receive loop: runs until the phone disconnects
    try:
        while True:
            text = await websocket.receive_text()
            try:
                envelope = json.loads(text)
            except json.JSONDecodeError:
                await chat_router.send_error(session, "invalid JSON")
                continue                       # keep the connection open
            await chat_router.handle_incoming(session, envelope)
    except WebSocketDisconnect:
        pass                                   # normal: tab closed / network lost
    except Exception as e:
        print(f"[ws] error with {session}: {e}")
    finally:
        # 4. Always clean up, whatever the reason we left the loop
        await chat_router.on_disconnect(session)
