"""
heartbeat.py — Detects dead connections.

Owner: Person 1
Spec: docs/PROJECT_SPEC.md (section 5.4)

Why we need it:
  When a phone closes its tab, the WebSocket closes properly and the server
  notices at once. But in AIRPLANE MODE the phone just goes silent: no
  "goodbye" ever reaches the server, so the connection looks open forever.

How it works:
  - Every PING_INTERVAL_S (2 s) we send {"type": "ping"} to every WebSocket phone.
  - A live phone answers {"type": "pong"}; any message it sends updates
    session.last_seen (see router.handle_incoming -> session.touch()).
  - Any session (WebSocket or long-polling) not heard from for
    SESSION_TIMEOUT_S (7 s) is treated as dead and removed.
  Result: a phone that disappears is removed from the online list in about 10 s,
  and its messages simply wait in the database until it reconnects.
"""

from __future__ import annotations

import asyncio
import time

from server.config import PING_INTERVAL_S, SESSION_TIMEOUT_S
from server.core import router
from server.core.connection_manager import manager


async def check_sessions() -> None:
    """One heartbeat round: remove dead sessions, ping the live WebSocket ones."""
    now = time.time()
    for session in manager.all_sessions():
        silent_for = now - session.last_seen
        if silent_for > SESSION_TIMEOUT_S:
            print(f"[heartbeat] {session} silent for {silent_for:.0f}s -> removing")
            await router.on_disconnect(session)
        elif session.transport == "ws":
            await router.safe_send(session, {"type": "ping"})
        # long-polling sessions are kept alive by their regular poll requests


async def run_heartbeat() -> None:
    """Runs forever in the background (started by main.py)."""
    while True:
        await asyncio.sleep(PING_INTERVAL_S)
        try:
            await check_sessions()
        except Exception as e:                 # the heartbeat must never stop
            print(f"[heartbeat] error: {e}")
