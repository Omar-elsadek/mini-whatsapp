

from __future__ import annotations

import time
from collections import deque

from fastapi import APIRouter

from server.core.connection_manager import manager

router = APIRouter()

WINDOW_S = 10            # messages/s and bytes/s are averaged over the last 10 s
LATENCY_SAMPLES = 50     # average latency over the last 50 acks

_started_at = time.time()
_total_messages = 0
_total_connections = 0
_recent_messages: deque[tuple[float, int]] = deque()     # (time, bytes)
_latencies: deque[float] = deque(maxlen=LATENCY_SAMPLES)


def record_connect(transport: str) -> None:
    global _total_connections
    _total_connections += 1


def record_disconnect(transport: str) -> None:
    pass        # live counts come straight from the connection manager


def record_message(num_bytes: int) -> None:
    global _total_messages
    _total_messages += 1
    _recent_messages.append((time.time(), num_bytes))


def record_latency(ms: float) -> None:
    _latencies.append(ms)


def _forget_old() -> None:
    """Drop messages older than WINDOW_S from the recent list."""
    limit = time.time() - WINDOW_S
    while _recent_messages and _recent_messages[0][0] < limit:
        _recent_messages.popleft()


@router.get("/api/metrics")
def get_metrics():
    _forget_old()
    window = min(WINDOW_S, max(time.time() - _started_at, 1))
    recent_bytes = sum(size for _, size in _recent_messages)
    return {
        "active_connections": manager.count(),
        "by_transport": {"ws": manager.count("ws"), "longpoll": manager.count("longpoll")},
        "online_users": len(manager.online_users()),
        "messages_per_sec": round(len(_recent_messages) / window, 2),
        "bytes_per_sec": round(recent_bytes / window, 1),
        "avg_latency_ms": round(sum(_latencies) / len(_latencies), 1) if _latencies else None,
        "total_messages": _total_messages,
        "total_connections": _total_connections,
        "uptime_s": int(time.time() - _started_at),
    }
