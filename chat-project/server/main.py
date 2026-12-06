"""
main.py — Entry point of the server.

Owner: Person 1
Spec: docs/PROJECT_SPEC.md

Run from the repo root:
    uvicorn server.main:app --host 0.0.0.0 --port 8000

Responsibilities:
  - create the FastAPI app
  - include the routers of every module (WebSocket, long-polling, auth, groups, metrics)
  - initialise the database on startup
  - start the heartbeat background task
  - serve the client/ folder as static web pages (must be mounted LAST)
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

# Absolute path to the client/ folder, so the server works from any directory
CLIENT_DIR = Path(__file__).resolve().parent.parent / "client"

app = FastAPI(title="CSEN 503 Real-Time Chat")

# TODO (P1): on startup -> db.init_db() and start heartbeat task
# TODO (P1): app.include_router(...) for websocket_protocol, longpoll_protocol,
#            auth_routes, group_routes, metrics


@app.get("/api/health")
def health():
    """Quick check that the server is running: open /api/health in a browser."""
    return {"status": "ok"}


# Serve the web client (index.html, chat.html, js/, css/).
# Mounted last so it does not hide the API routes above.
app.mount("/", StaticFiles(directory=CLIENT_DIR, html=True), name="client")
