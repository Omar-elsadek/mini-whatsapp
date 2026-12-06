"""
 Tracks who is online and their open sessions.


A *session* = one open connection from one device (a phone tab, a laptop tab...).

One user can have several sessions at once (e.g. logged in on phone + laptop).

The ConnectionManager keeps a dictionary:  username -> list of that user's sessions.
Both protocols (WebSocket and long-polling) create their own kind of Session, so
the rest of the server never needs to know which protocol a user is on.
"""

import time


class Session:
    """
      - WebSocketSession.send  -> pushes the message down the open WebSocket
      - LongPollSession.send   -> puts the message in a queue for the next poll
    """

    def __init__(self, username: str, transport: str):
        self.username = username          # who is connected
        self.transport = transport        # "ws" or "longpoll"
        self.last_seen = time.time()      # last time we heard from this device

    def touch(self) -> None:
        """Mark the session as alive right now (called on every message / pong / poll)."""
        self.last_seen = time.time()

    async def send(self, envelope: dict) -> None:
        """Send one JSON message (a dict) to this device. Implemented by subclasses."""
        raise NotImplementedError

    async def close(self) -> None:
        """Close the underlying connection. Subclasses override if needed."""
        pass

    def __repr__(self) -> str:
        return f"<Session {self.username} via {self.transport}>"


class ConnectionManager:
    """
    Keeps track of every open session, grouped by username.

    Example of the internal dictionary:
        {
            "ali":  [<Session ali via ws>],
            "omar": [<Session omar via ws>, <Session omar via longpoll>],
        }

    Note: FastAPI runs on a single event loop, and none of these methods
    contain an `await`, so each one runs completely without interruption.
    That is why no lock is needed here.
    """

    def __init__(self):
        self._sessions: dict[str, list[Session]] = {}

    def add_session(self, session: Session) -> None:
        """Register a new open connection for a user."""
        self._sessions.setdefault(session.username, []).append(session)

    def remove_session(self, session: Session) -> bool:
        """
        Remove a connection.
        Returns True if it was removed, False if it was already gone.
        (The heartbeat and the protocol code may both try to remove the same
        dead session; the return value lets the caller run cleanup only once.)
        """
        user_sessions = self._sessions.get(session.username)
        if not user_sessions or session not in user_sessions:
            return False
        user_sessions.remove(session)
        if not user_sessions:                 # user has no devices left -> offline
            del self._sessions[session.username]
        return True

    def get_sessions(self, username: str) -> list[Session]:
        """All open sessions of one user (a copy, so callers can loop safely)."""
        return list(self._sessions.get(username, []))

    def is_online(self, username: str) -> bool:
        """True if the user has at least one open session."""
        return username in self._sessions

    def online_users(self) -> list[str]:
        """Usernames of everyone currently online, sorted alphabetically."""
        return sorted(self._sessions.keys())

    def all_sessions(self) -> list[Session]:
        """Every open session of every user (used by the heartbeat and metrics)."""
        return [s for sessions in self._sessions.values() for s in sessions]

    def count(self, transport: str | None = None) -> int:
        """Number of open sessions, optionally only for one transport ("ws" / "longpoll")."""
        return sum(1 for s in self.all_sessions()
                   if transport is None or s.transport == transport)


# One shared instance used by the whole server.
# Other files do:  from server.core.connection_manager import manager
manager = ConnectionManager()