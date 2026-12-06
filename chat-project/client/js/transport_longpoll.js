/*
 * transport_longpoll.js — Long-polling transport (Protocol B, client side).
 * Owner: Person 2
 * Spec: docs/PROJECT_SPEC.md
 *
 * TODO:
 *   - same interface as transport_ws.js
 *   - loop GET /lp/poll; send with POST /lp/send; reply pong to ping; retry on network error
 */
