"""
connection_manager.py — Tracks who is online and their open sessions.

Owner: Person 1
Spec: docs/PROJECT_SPEC.md

TODO:
  - Session base class: username, transport ('ws'/'longpoll'), last_seen, async send(envelope), async close()
  - ConnectionManager: add_session, remove_session, get_sessions(username), online_users(), all_sessions()
"""
