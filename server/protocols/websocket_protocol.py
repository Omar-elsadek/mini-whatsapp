"""
websocket_protocol.py — Protocol A: WebSocket endpoint /ws.

Owner: Person 1
Spec: docs/PROJECT_SPEC.md

TODO:
  - endpoint /ws?token=...; invalid token -> close(code=4001)
  - WebSocketSession.send -> websocket.send_json(envelope)
  - loop: receive_json -> router.handle_incoming; finally router.on_disconnect
"""
