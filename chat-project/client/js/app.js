/*
 * app.js — Chat logic.
 * Owner: Person 3
 * Spec: docs/PROJECT_SPEC.md
 *
 * TODO:
 *   - load history from /api/history
 *   - seenIds set (ignore duplicates), always send ack for received chat
 *   - pending map: re-send unconfirmed messages every 3 s with the same id
 *   - put each message in the right chat log, sort by server_ts
 *   - pick transport from localStorage protocol setting
 */
