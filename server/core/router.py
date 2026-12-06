"""
router.py — Routes, stores and delivers messages (the core of the system).

Owner: Person 1
Spec: docs/PROJECT_SPEC.md

TODO:
  - handle_incoming(session, envelope): chat / ack / pong / invalid -> error
  - chat: set from + server_ts, save (skip if duplicate id), reply 'sent', add deliveries, push to online sessions
  - ack: db.mark_acked + metrics.record_latency
  - on_connect(session): add session, broadcast presence, send all unacked messages
  - on_disconnect(session): remove session, broadcast presence
  - wrap every send in try/except; a failing session is removed, others continue
"""
