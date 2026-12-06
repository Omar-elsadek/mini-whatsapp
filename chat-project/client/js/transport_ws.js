/*
 * transport_ws.js — WebSocket transport (Protocol A, client side).
 * Owner: Person 3
 * Spec: docs/PROJECT_SPEC.md
 *
 * TODO:
 *   - interface: connect(token, onEnvelope, onStatus), send(envelope), close()
 *   - reply pong to ping; auto-reconnect every 2 s and on the 'online' event
 */
