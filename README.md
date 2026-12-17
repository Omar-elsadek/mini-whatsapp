# Real-Time Client-Server Messaging System

CSEN 503 — Winter 2026

A real-time chat app that works on one local Wi-Fi network or hotspot. A laptop runs a Python **FastAPI** server. Each phone opens the chat as a web page served by the laptop, so nothing needs installing.

- Messages are delivered instantly, with no loss and no duplicates, including after a phone goes offline and comes back.
- Two application-layer protocols: **WebSocket** and **HTTP long-polling**.
- Extra features: **registration and login with a database** and **group chat**.
- A live dashboard shows server metrics.

Full technical spec: [`docs/PROJECT_SPEC.md`](docs/PROJECT_SPEC.md)
Design report: [`docs/design_report.pdf`](docs/design_report.pdf)

## How to run

1. Install Python 3.11+, then from the repo root run:
   ```
   pip install -r requirements.txt
   python run.py
   ```

This starts the server and opens the chat and the dashboard. The terminal shows the link and a QR code for the phones.
(Or start only the server: `python -m uvicorn server.main:app --host 0.0.0.0 --port 8000`)
2. Connect the phones to the same Wi-Fi or hotspot as the laptop.
3. On each phone, scan the QR code or open the link shown in the terminal (`http://<laptop-ip>:8000`).
4. To see the metrics dashboard, open `http://<laptop-ip>:8000/dashboard.html`.



## Folder structure

```
server/
  main.py           app entry point
  config.py         shared constants
  core/             connection manager, message router, heartbeat
  protocols/        WebSocket (Protocol A), long-polling (Protocol B)
  metrics/          live server metrics
  auth/             registration, login, history
  groups/           group chat
  db/               SQLite database
client/             web pages, CSS and JavaScript for the phones
tests/perf/         performance test scripts and results
docs/               spec and design report
```

## Team and parts

| Member | Part |
|---|---|
| Person 1 — [Omar (@Omar-elsadek)](https://github.com/Omar-elsadek)| Server core and Protocol A (WebSocket) |
| Person 2 — [Paula (@PaulaBarty)](https://github.com/PaulaBarty) | Protocol B (long-polling), metrics, performance evaluation |
| Person 3 — [Youssef (@yousseefbertela)](https://github.com/yousseefbertela) | Client chat app |
| Person 4 — [Mohamed (@mohamedhesham123)](https://github.com/mohamedhesham123) | Registration, database and group chat |

### Server core and WebSocket — Person 1

The server's core: it accepts the phones, keeps track of who is online, and delivers every message exactly once.

- **Entry point:** `server/main.py` creates the FastAPI app, creates the database tables and starts the heartbeat on startup, loads every module's `router`, and serves `client/`. At startup it prints the link for phones and a QR code (`core/join_qr.py`). `python run.py` starts the server and opens the chat and the dashboard in the browser.
- **Sessions:** `core/connection_manager.py`. A `Session` is one open connection from one device, and each protocol has its own `send()`. `ConnectionManager` maps each user to their open devices.
- **Router:** `core/router.py` holds all chat logic, shared by both protocols:
  - the server overwrites `from` with the logged-in user and checks every field
  - it saves the message (a repeated `id` is confirmed with `sent` but not delivered again) and replies `sent`
  - it writes one delivery row per recipient *before* sending
  - a delivery is only marked done when the recipient sends `ack`
  - on every (re)connect, the router marks the user online, sends everyone the online list, and sends the user all unacked messages (offline sync)
- **Protocol A:** `protocols/websocket_protocol.py`, at `ws://<ip>:8000/ws?token=<token>`. There is one JSON envelope per WebSocket frame, so messages never merge or split. An invalid token closes the connection with code 4001.
- **Dropped clients:** `core/heartbeat.py` pings every 2 s. Any message from a phone counts as a sign of life, and a session silent for 7 s is removed (airplane mode is detected in about 7–9 s). A failed send removes only that session; everyone else keeps chatting.
- **Database switch:** `core/storage.py` picks the real SQLite database or the in-memory test one (`core/memory_db.py`) using `USE_MEMORY_DB` in `config.py`. `tests/check_database.py` checks that the database matches what the router expects.

### Long-polling, metrics and performance — Person 2
Protocol B, the live metrics, and the performance evaluation.

- **Protocol B (HTTP long-polling):** `server/protocols/longpoll_protocol.py`. It uses the same JSON envelopes as WebSocket, but only plain HTTP requests:
  - **Send:** `POST /lp/send?token=<token>` with one envelope (`chat`, `ack` or `pong`). The answer is `{"ok": true}`; replies such as `sent` arrive with the next poll.
  - **Receive:** `GET /lp/poll?token=<token>`. The server holds the request for up to 5 s and answers with a JSON array of envelopes, or `[]`. The phone polls again immediately.
  - **Sessions:** the first request of a login creates a `LongPollSession`, whose `send()` puts envelopes in a queue for the next poll, and calls the same `router.on_connect` as WebSocket (presence + offline sync). Every request calls `session.touch()`; the heartbeat removes a session after 7 s without polls.
  - **No loss:** a poll answer can be lost if the phone drops while it is on its way, so a chat handed out but not acked within 4 s is included again in the next poll. The phone ignores the duplicate id and acks again.
  - **Bad token:** HTTP 401, and the page goes back to login.
- **Phone side:** `client/js/transport_longpoll.js` (`longpollTransport`) has the same `connect` / `send` / `close` interface as the WebSocket transport, so `app.js` can use either. After a network error it retries every 2 s, or immediately when the browser's `online` event fires.
- **Metrics:** `server/metrics/metrics.py`. The router calls `record_connect`, `record_disconnect`, `record_message` and `record_latency`. `GET /api/metrics` returns:
  - active connections (WebSocket / long-polling)
  - online users
  - messages/s and bytes/s over the last 10 s
  - average delivery latency over the last 50 acks (server stores the message → recipient's ack arrives, on the server's clock)
  - total messages and uptime
- **Dashboard:** `client/dashboard.html`, at `http://<laptop-ip>:8000/dashboard.html`. It refreshes every second without reloading the page.
- **Performance tests:** `tests/perf/perf_test.py`. Fake clients send and receive like phones; sender and receiver run in one program, so latency is measured on one clock. It runs three tests:
  1. WebSocket vs long-polling latency
  2. 2, 5, 10 and 20 clients sending at once
  3. group (4 recipients) vs direct message latency

  Run it while the server is running: `python -m tests.perf.perf_test --samples 30`. Results are saved to `tests/perf/results/results.md`, and they are in `docs/design_report.pdf`.

### Client chat app — Person 3

The phone page is `client/chat.html`: plain HTML, CSS and JavaScript, with no framework and no build step.

- **Layout:** WhatsApp-style. On a phone you see the chat list, and tapping a chat slides it in (the phone's back button returns to the list). On a laptop the list and the chat are side by side.
- **Separate chat logs:** every conversation has its own log, keyed `u:<username>` for direct chats and `g:<groupId>` for groups, so group messages can never land in a one-to-one chat.
- **No loss:** each message gets a unique id (`makeId()`), is shown at once with a clock icon, and is re-sent every 3 s with the same id until the server answers `sent` (then a ✓ appears). Unconfirmed messages are also kept in localStorage, so they survive a page reload.
- **No duplicates:** a `seenIds` set ignores any id already shown. Every received `chat` is still acked, so the server stops re-delivering.
- **Auto-reconnect:** the WebSocket transport retries every 2 s, reconnects at once on the browser's `online` event, and treats 10 s without a server `ping` as a dead link. After reconnecting it re-sends pending messages and reloads history.
- **Exact text:** messages are built with `JSON.stringify`, read with `JSON.parse`, and shown with `textContent`, so Arabic, quotes, `{}`, `|`, `\`, `\n` and multiple lines appear exactly as typed.
- **Files:** `js/app.js` (logic), `js/ui.js` (drawing only), `js/transport_ws.js` (WebSocket), `js/utils.js` (helpers), `css/style.css`.
- **Testing two users on one laptop:** open `http://localhost:8000` in one tab and `http://127.0.0.1:8000` in another. Each address keeps its own login; two tabs on the same address share one.

What the other parts need to match (not fixed by the spec):

- **Login page (P4):** save the login in localStorage as `token`, `username` and `protocol` (`"ws"` or `"longpoll"`). Not logged in, or a bad token, sends the user back to `index.html`.
- **Long-polling (P2):** name the object `longpollTransport` (not `transport`), with the same `connect(token, onEnvelope, onStatus)`, `send(envelope)` and `close()`.
- **Groups (P4):** `groups.js` loads after `app.js`. Put the "New group" button in `<div id="group-actions">`, and after creating a group call `await chatApp.refreshGroups(); chatApp.openGroup(id);`.
- **Server (P1):** reply `sent` to a re-sent chat too, even when `save_message` returns False. If a chat is rejected, put its `id` in the `error` envelope so the client stops re-sending it.
- **style.css:** shared by every page. Rules that take over the whole screen only apply to `<body class="chat-page">`.

### Registration, database and group chat — Person 4

- **Registration and login.** In [index.html](client/index.html), choose a protocol and register or sign in. [auth.js](client/js/auth.js) saves the token, username and protocol in local storage, then opens the chat page.
- **Accounts and history.** [auth_routes.py](server/auth/auth_routes.py) handles registration, login, user lists and message history. [database.py](server/db/database.py) stores salted bcrypt password hashes and message history in SQLite. Keeping the same database file preserves accounts and messages across server restarts.
- **Group chat.** Select **New group**, enter a name and choose members. [groups.js](client/js/groups.js) sends the request to [group_routes.py](server/groups/group_routes.py), refreshes the conversation list and opens the new group. Group conversations use a separate ID from direct chats.

**Quick check.** Create a group with three accounts. Disconnect one member, send two numbered messages, then reconnect. Each message should appear once in the group and stay out of direct chats. Sign in on a second device to check that the history loads.
