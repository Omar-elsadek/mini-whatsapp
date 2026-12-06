"""
longpoll_protocol.py — Protocol B: HTTP long-polling (/lp/send, /lp/poll).

Owner: Person 2
Spec: docs/PROJECT_SPEC.md

TODO:
  - LongPollSession with an asyncio.Queue; send() puts envelopes in the queue
  - POST /lp/send?token= : body is one envelope -> router.handle_incoming
  - GET /lp/poll?token= : wait up to POLL_HOLD_S, return list of envelopes or []
  - first poll = on_connect; no poll for SESSION_TIMEOUT_S = session dead
"""
