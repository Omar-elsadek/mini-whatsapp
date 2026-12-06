"""
main.py — Entry point of the server.

Owner: Person 1
Spec: docs/PROJECT_SPEC.md

Run from the repo root:
    python -m uvicorn server.main:app --host 0.0.0.0 --port 8000 --reload

What this file does:
  1. On startup: create the database tables and start the heartbeat.
  2. Plug in the routes of every module (each module defines `router = APIRouter()`).
  3. Serve the client/ folder (the phone web pages). This must come LAST.
"""

from __future__ import annotations

import asyncio
import importlib
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from server.core.heartbeat import run_heartbeat
from server.core.storage import db

# Absolute path to the client/ folder, so the server works from any directory
CLIENT_DIR = Path(__file__).resolve().parent.parent / "client"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Code before `yield` runs when the server starts, code after it when it stops."""
    db.init_db()                                       # create tables if missing
    heartbeat_task = asyncio.create_task(run_heartbeat())   # runs in the background
    print("[main] server started")
    yield
    heartbeat_task.cancel()                            # stop the heartbeat on shutdown


app = FastAPI(title="CSEN 503 Real-Time Chat", lifespan=lifespan)


@app.get("/api/health")
def health():
    """Quick check that the server is running: open /api/health in a browser."""
    return {"status": "ok"}


# Every module that has HTTP/WebSocket routes. Each file must define
#     router = APIRouter()
# A module that is not written yet is skipped, so the server still starts.
ROUTE_MODULES = [
    "server.protocols.websocket_protocol",   # Person 1 - Protocol A
    "server.protocols.longpoll_protocol",    # Person 2 - Protocol B
    "server.metrics.metrics",                # Person 2 - /api/metrics
    "server.auth.auth_routes",               # Person 4 - register / login / history
    "server.groups.group_routes",            # Person 4 - groups
]

for module_name in ROUTE_MODULES:
    module = importlib.import_module(module_name)
    module_router = getattr(module, "router", None)
    if module_router is None:
        print(f"[main] {module_name}: no `router` yet - skipped")
    else:
        app.include_router(module_router)
        print(f"[main] {module_name}: routes loaded")


# Serve the web client (index.html, chat.html, js/, css/).
# Mounted last so it does not hide the routes above.
app.mount("/", StaticFiles(directory=CLIENT_DIR, html=True), name="client")
