"""
config.py — Shared constants for the server.

Owner: Person 1
Spec: docs/PROJECT_SPEC.md (sections 5.2-5.4)
"""

HOST = "0.0.0.0"   # listen on all network interfaces so phones can connect
PORT = 8000

# Heartbeat (Person 1)
PING_INTERVAL_S = 3        # server sends "ping" every 3 seconds
SESSION_TIMEOUT_S = 10     # a session silent for 10 s is considered dead

# Long-polling (Person 2)
POLL_HOLD_S = 5            # server holds a /lp/poll request up to 5 s

# Database (Person 4)
DB_PATH = "chat.db"

PING_INTERVAL_S = 2        # server sends "ping" every 2 seconds
SESSION_TIMEOUT_S = 7      # a session silent for 7 s is considered dead (removed within ~7-9 s)

USE_MEMORY_DB = False;
