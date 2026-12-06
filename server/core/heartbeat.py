"""
heartbeat.py — Detects dead connections.

Owner: Person 1
Spec: docs/PROJECT_SPEC.md

TODO:
  - background loop every PING_INTERVAL_S: send 'ping' to every WebSocket session
  - remove sessions whose last_seen is older than SESSION_TIMEOUT_S (both transports)
"""
