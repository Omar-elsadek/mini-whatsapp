# CSEN 503 Project — Shared Team Spec

**Real-Time Client-Server Messaging System — Winter 2026**

This file is the single source of truth for the team. Every member (and every member's AI assistant) should read it fully before writing code. If you want to change anything in the **Shared Contracts** section (message format, endpoints, function names, database tables), agree with the team first, then update this file.

---

## 1. What we are building

A small WhatsApp-style chat that works inside one Wi-Fi network or hotspot.

- **Server:** one laptop runs a Python **FastAPI** server.
- **Clients:** each team member's phone opens a web page served by that laptop, for example `http://192.168.1.10:8000`. No app install is needed.
- **Message path:** Phone A → server → Phone B. If B is offline, the server stores the message and delivers it automatically when B reconnects.

What the system must do:

- Deliver messages **instantly**, with **no loss** and **no duplicates**.
- Let many phones connect at once without any phone slowing down the others.
- Recover when a phone drops: the server must not crash, and the other phones keep chatting.
- Auto-sync a phone that comes back online. The user does not refresh anything.
- Give each conversation its own chat log in the UI.
- Show live server metrics on a dashboard page.
- Run over **two application-layer protocols**:
  - **WebSocket** with our JSON message format
  - **HTTP long-polling**
- Include **two extra features**:
  - **registration and login with a database**
  - **group chat**
- Come with a performance evaluation and a 3-page PDF report.

---

## 2. Tech stack

| Part | Choice |
|---|---|
| Server | Python 3.11+, FastAPI, Uvicorn |
| Database | SQLite through Python's built-in `sqlite3` |
| Password hashing | `bcrypt` library |
| Client | Plain HTML, CSS and JavaScript. No framework and no build step. FastAPI serves it as static files. |
| Message format | JSON, for every message on both protocols |

`requirements.txt`:

```
fastapi
uvicorn[standard]
bcrypt
httpx
websockets
```

To run the server, start it from the repo root:

```
pip install -r requirements.txt
uvicorn server.main:app --host 0.0.0.0 --port 8000
```

Phones then open `http://<laptop-ip>:8000`. The metrics dashboard is at `http://<laptop-ip>:8000/dashboard.html`.

---

## 3. Repository structure and ownership

Each person owns specific files. Only edit someone else's file if you have agreed it with them. This keeps contributions clear in Git.

```
chat-project/
├── README.md                       # everyone (each writes own section)
├── requirements.txt                # P1
├── docs/
│   ├── PROJECT_SPEC.md             # this file
│   └── design_report.pdf           # final 3-page report (everyone)
├── server/
│   ├── main.py                     # P1  creates app, mounts routers + static files, starts heartbeat
│   ├── config.py                   # P1  constants (ports, timeouts)
│   ├── core/
│   │   ├── connection_manager.py   # P1  who is online, sessions per user
│   │   ├── router.py               # P1  route/store/deliver messages, acks, offline sync
│   │   └── heartbeat.py            # P1  detects dead connections
│   ├── protocols/
│   │   ├── websocket_protocol.py   # P1  Protocol A
│   │   └── longpoll_protocol.py    # P2  Protocol B
│   ├── metrics/
│   │   └── metrics.py              # P2  counters + /api/metrics + /dashboard
│   ├── auth/
│   │   └── auth_routes.py          # P4  /api/register, /api/login, /api/history
│   ├── groups/
│   │   └── group_routes.py         # P4  /api/groups
│   └── db/
│       └── database.py             # P4  all SQLite code
├── client/
│   ├── index.html                  # P4  login / register page
│   ├── chat.html                   # P3  main chat page
│   ├── dashboard.html              # P2  metrics dashboard page
│   ├── css/style.css               # P3
│   └── js/
│       ├── app.js                  # P3  chat logic: dedupe, resend, acks, reconnect
│       ├── ui.js                   # P3  rendering chats and messages
│       ├── utils.js                # P3  makeId(), helpers
│       ├── transport_ws.js         # P3  WebSocket transport
│       ├── transport_longpoll.js   # P2  long-polling transport
│       ├── auth.js                 # P4  login/register page logic
│       └── groups.js               # P4  create group UI + group list
└── tests/
    └── perf/                       # P2  performance test scripts + results
```

---

## 4. How a message travels (everyone must be able to explain this)

1. Alice types "hi" to Bob. The client builds a `chat` message with a unique `id` and sends it through the chosen transport (WebSocket or long-polling).
2. The server receives it and saves it to the database. If that `id` already exists, it is a re-send, so the server does not save it again.
3. The server creates a **delivery record** for each recipient with `acked = 0`. A direct message has one recipient. A group message has one record per member except the sender.
4. The server replies to Alice with `sent`, meaning "I have it". If Alice gets no `sent` within 3 s, she re-sends the same message with the same `id`.
5. If Bob is online, the server pushes the message to every open session Bob has.
6. Bob's client displays it, unless it has already seen that `id`, and replies `ack`.
7. When the server receives the ack, it marks Bob's delivery record `acked = 1` and records the latency for metrics.
8. If Bob was offline, his delivery stays `acked = 0`. When Bob reconnects, the server immediately sends him **all** unacked messages. This is the offline sync.

Why this gives **no loss**:

- The sender keeps re-sending until the server confirms with `sent`.
- The server keeps re-delivering until the recipient sends `ack`.

Why this gives **no duplicates**:

- The server ignores an `id` it has already stored.
- The client ignores an `id` it has already displayed.

---

## 5. Shared contracts (do not change without team agreement)

### 5.1 Message envelope (JSON)

Every message on **both** protocols is one JSON object of this shape:

```json
{
  "type": "chat",
  "id": "k3j9x2-1733480000123",
  "from": "ali",
  "to": "omar",
  "chat_type": "direct",
  "body": "hello \"world\" | {} \\n مرحبا",
  "ts": 1733480000123,
  "server_ts": 1733480000150
}
```

| Field | Meaning |
|---|---|
| `type` | Message kind. See the table below. |
| `id` | Unique message ID, generated **by the sending client** with `makeId()`. |
| `from` | Sender username. **The server overwrites this** with the logged-in user, so clients cannot fake it. |
| `to` | Recipient username, or group ID when `chat_type` is `"group"`. |
| `chat_type` | `"direct"` or `"group"`. |
| `body` | The text exactly as typed. Never trimmed, escaped or changed. |
| `ts` | Client send time in milliseconds since the epoch. Used for display only. |
| `server_ts` | Set by the server when it stores the message. Used for ordering. |

Message types:

| `type` | Direction | Fields used | Meaning |
|---|---|---|---|
| `chat` | client → server | id, to, chat_type, body, ts | Send a message |
| `chat` | server → client | all fields | Deliver a message |
| `sent` | server → client | id, server_ts | Server stored your message |
| `ack` | client → server | id | I received and displayed this message |
| `ping` | server → client | — | Heartbeat check |
| `pong` | client → server | — | Heartbeat reply |
| `presence` | server → client | `online: ["ali", "omar"]` | List of online users, sent whenever it changes |
| `error` | server → client | `message` | Something was wrong with the request |

Rules:

- Always build messages with `JSON.stringify` / `json.dumps` and read them with `JSON.parse` / `json.loads`. **Never** build or split message strings by hand. This is what keeps Arabic text, quotes, `|`, `\`, `\n` and multiple lines intact.
- In the UI, **always** display text with `element.textContent`, never `innerHTML`.
- `makeId()` must **not** use `crypto.randomUUID()`. It only works on HTTPS pages, and we serve plain HTTP. Use `Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10)`.
- The client must send `ack` for **every** `chat` it receives, including duplicates it ignores. Otherwise the server keeps re-delivering.

### 5.2 Protocol A: WebSocket (owner P1)

- Endpoint: `ws://<host>:8000/ws?token=<token>`. An invalid token closes the socket with code 4001.
- One JSON envelope per WebSocket message. WebSocket frames keep messages separate, so they are never merged or split.
- On connect:
  1. register the session
  2. send `presence` to everyone
  3. send this user all unacked messages
- On receiving `pong`, update the session's `last_seen`.

### 5.3 Protocol B: HTTP long-polling (owner P2)

Long-polling means the phone asks the server for new messages, and the server holds that request open until there is something to return or a timeout passes.

- **Send:** `POST /lp/send?token=<token>`. The body is one envelope (`chat`, `ack` or `pong`). The response is an array of any immediate replies, such as `sent`.
- **Receive:** `GET /lp/poll?token=<token>`.
  - The server waits up to **5 s** for messages.
  - It returns a JSON array of envelopes, or `[]` on timeout.
  - The client immediately sends the next poll.
- **Session alive:** a session counts as alive while it keeps polling. If no poll arrives for **10 s**, the session is dead and gets removed.
- **First poll:** works like the WebSocket connect. Register the session, send `presence`, and queue all unacked messages for this user.

### 5.4 Sessions (shared between protocols)

Both protocols plug into the same core through a **session** object, so the router never needs to know which protocol a user is on.

```python
class Session:          # base class in core/connection_manager.py (P1)
    username: str
    transport: str      # "ws" or "longpoll"
    last_seen: float    # time.time() of last activity
    async def send(self, envelope: dict) -> None: ...
    async def close(self) -> None: ...
```

How each protocol implements it:

- `WebSocketSession.send` → `await websocket.send_json(envelope)`
- `LongPollSession.send` → `await self.queue.put(envelope)`. The pending `GET /lp/poll` takes messages from the queue.

`ConnectionManager` (P1) interface:

```python
add_session(session)
remove_session(session)
get_sessions(username) -> list[Session]
online_users() -> list[str]
all_sessions() -> list[Session]
```

Router (P1) entry point. **Both protocols call this** for every incoming envelope:

```python
async def handle_incoming(session: Session, envelope: dict) -> None
async def on_connect(session: Session) -> None    # presence + unacked sync
async def on_disconnect(session: Session) -> None
```

Heartbeat (P1) behaviour:

- Every 3 s, send `ping` to every WebSocket session.
- Remove any session whose `last_seen` is older than 10 s, on either transport.
- A dropped phone should leave the active-connection count within about 10 s.

### 5.5 Database (owner P4), `server/db/database.py`

Tables:

```sql
users(username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, created_at INTEGER)
tokens(token TEXT PRIMARY KEY, username TEXT NOT NULL)
messages(id TEXT PRIMARY KEY, sender TEXT, recipient TEXT, chat_type TEXT,
         body TEXT, ts INTEGER, server_ts INTEGER)
deliveries(message_id TEXT, recipient TEXT, acked INTEGER DEFAULT 0,
           PRIMARY KEY (message_id, recipient))
groups(id TEXT PRIMARY KEY, name TEXT, created_by TEXT)
group_members(group_id TEXT, username TEXT, PRIMARY KEY (group_id, username))
```

Functions that other people call. Keep these exact names and signatures:

```python
init_db() -> None
create_user(username, password) -> bool            # False if taken; stores bcrypt hash
verify_user(username, password) -> bool
create_token(username) -> str                      # secrets.token_hex(16)
user_from_token(token) -> str | None
save_message(msg: dict) -> bool                    # False if id already exists
add_delivery(message_id, recipient) -> None
mark_acked(message_id, recipient) -> None
get_unacked(username) -> list[dict]                # ordered by server_ts
get_history(username) -> list[dict]                # all direct msgs to/from user + msgs of user's groups
create_group(name, members: list[str], creator) -> str   # returns group id, creator included
get_group_members(group_id) -> list[str]
get_user_groups(username) -> list[dict]            # [{id, name, members}]
user_exists(username) -> bool
list_users() -> list[str]
```

Until `database.py` is ready, P1 may use a small in-memory stub with the **same function names**, then switch to the real file.

### 5.6 REST endpoints (plain HTTP JSON; not counted as a protocol)

| Method and path | Owner | Body / query | Returns |
|---|---|---|---|
| `POST /api/register` | P4 | `{username, password}` | `{ok, token}` or 400 |
| `POST /api/login` | P4 | `{username, password}` | `{ok, token}` or 401 |
| `GET /api/history?token=` | P4 | — | list of envelopes |
| `GET /api/users?token=` | P4 | — | list of usernames |
| `POST /api/groups?token=` | P4 | `{name, members: [...]}` | `{id, name, members}` |
| `GET /api/groups?token=` | P4 | — | list of groups |
| `GET /api/metrics` | P2 | — | metrics JSON (below) |

### 5.7 Metrics (owner P2), `server/metrics/metrics.py`

Functions that P1's code calls:

```python
record_connect(transport: str)
record_disconnect(transport: str)
record_message(num_bytes: int)          # on every incoming chat
record_latency(ms: float)               # on ack: now - server_ts of that message
```

`GET /api/metrics` returns:

```json
{
  "active_connections": 4,
  "by_transport": {"ws": 3, "longpoll": 1},
  "messages_per_sec": 1.6,
  "bytes_per_sec": 210.0,
  "avg_latency_ms": 42.5,
  "total_messages": 128,
  "uptime_s": 900
}
```

Notes:

- Messages and bytes per second are averaged over the last 10 seconds.
- The average latency is taken over the last 50 acks.
- Latency is measured entirely on the server's clock: from storing a message to receiving its ack. That way phone clocks don't matter.

`client/dashboard.html` fetches `/api/metrics` every second and updates the numbers without reloading the page.

### 5.8 Client transport interface (P3 for WS, P2 for long-poll)

Both `transport_ws.js` and `transport_longpoll.js` expose the same object, so `app.js` can switch between them:

```js
const transport = {
  connect(token, onEnvelope, onStatus) {}, // onStatus("online" | "offline")
  send(envelope) {},                        // send one envelope object
  close() {}
};
```

- **Reconnecting:** each transport reconnects by itself. After a disconnect it retries every 2 s, and also immediately when the browser's `online` event fires.
- **Heartbeat:** each transport answers `ping` with `pong` by itself.
- **Choosing the protocol:** the login page has a "Protocol" dropdown (WebSocket / Long-polling). The choice is saved in `localStorage` together with the token and username. Both protocols run on the server at the same time.

---

## 6. Work division

### Person 1: Server core and Protocol A (WebSocket)

**Builds:**

- `server/main.py` and `config.py`: create the FastAPI app, include every router, serve `client/` as static files, run `init_db()` on startup, start the heartbeat task.
- `core/connection_manager.py`: the `Session` base class and the `ConnectionManager` (section 5.4).
- `core/router.py`:
  - `handle_incoming`, `on_connect`, `on_disconnect`
  - store message → send `sent` → create deliveries (fan out to group members) → push to online sessions
  - on `ack`: `mark_acked` and `record_latency`
  - on connect: send all unacked messages
- `core/heartbeat.py`: ping every 3 s and remove sessions that have been silent for 10 s.
- `protocols/websocket_protocol.py`: the `/ws` endpoint and `WebSocketSession`.
- Crash safety:
  - wrap every send in try/except
  - one broken socket must never stop the loop or affect others
  - invalid JSON gets an `error` reply instead of crashing

**First milestone (do first, everyone depends on it):** two browser tabs can chat over WebSocket using the envelope format.

**In the report:** Protocol A description (message types, fields, rules), the reliability design (ids, sent, ack, offline sync) and the dropped-client handling.

### Person 2: Protocol B (long-polling), metrics, performance evaluation

**Builds:**

- `protocols/longpoll_protocol.py`: `/lp/send`, `/lp/poll` and `LongPollSession`, with the queue-based `send`, the 5 s hold and the 10 s dead-session rule.
- `client/js/transport_longpoll.js`: the same interface as the WebSocket transport.
- `metrics/metrics.py` with `/api/metrics`, plus `client/dashboard.html`, which refreshes live every second.
- `tests/perf/`: Python scripts using `websockets` and `httpx` that act as fake clients. Measure at least 3 metrics, each with 10+ samples, tables or charts, and an explanation:
  1. **Protocol comparison:** latency, WebSocket vs long-polling.
  2. **Scalability:** latency and throughput with 2, 5, 10 and 20 clients.
  3. **Additional-feature comparison:** group message delivery (3+ members) vs direct message latency.
  4. Optional: near vs far from the Wi-Fi router, tested with real phones.

**In the report:** Protocol B description, how A and B differ (persistent push connection vs repeated request/response, overhead, latency), and the whole performance section.

### Person 3: Client chat app

**Builds:**

- `chat.html`, `css/style.css` and `js/ui.js`:
  - a list of users and groups on one side
  - clicking one opens **its own separate chat log**
  - a message input and a send button
  - online indicators from `presence`
  - must be usable on a phone screen
- `js/app.js`:
  - loads history from `/api/history` on startup
  - keeps a `seenIds` set so duplicates never display
  - keeps a `pending` map of messages sent but not yet confirmed with `sent`, and re-sends them every 3 s with the same id
  - sends `ack` for every received `chat`
  - puts every message into the correct chat log (direct: the other person; group: the group id)
  - sorts by `server_ts`
- `js/transport_ws.js`: the WebSocket transport, with auto-reconnect and `pong` replies.
- `js/utils.js`: `makeId()` and small helpers.
- Displays everything with `textContent` so special characters show exactly as typed.

**In the report:** client design (separate chat logs, dedupe, resend, auto-reconnect) and how encapsulation is kept correct (JSON and WebSocket frames, no manual string splitting).

### Person 4: Additional features (registration + database, group chat)

**Builds:**

- `db/database.py`: every table and function in section 5.5.
  - Passwords are hashed with bcrypt, never stored in plain text.
  - **Deliver this file early**, because P1 and the others depend on it.
- `auth/auth_routes.py`: register, login, history and users endpoints. A wrong password returns 401.
- `client/index.html` and `js/auth.js`:
  - a login/register page with the protocol dropdown
  - after login, save the token, username and protocol, then go to `chat.html`
- `groups/group_routes.py` and `client/js/groups.js`:
  - create a group by choosing members
  - list the user's groups so P3's UI can show them as chats
- Checks to make sure pass:
  - logging in on a second device shows the full history
  - restarting the server loses no message
  - an offline group member gets every missed group message exactly once
  - group messages never appear in one-to-one chats

**In the report:** for both features, what it does, how it works (main design decision: bcrypt hashing and token login; one delivery record per group member) and its known limits.

### Shared by everyone

- **Oral defense:** every member must be able to explain section 4 (how a message travels) and quickly find their own code. The TA can ask anyone about any part.
- **README.md:**
  - P1 writes the project overview and run steps.
  - Each person adds a short section on their own part.
- **Final PDF (3 pages max, bullet points, 11–12 pt):** each person writes their part as listed above. P1 merges it.
- **Commits:** commit small and often, from your own GitHub account, to your own files. A member with no commits loses their grade.

---

## 7. Order of work

1. **P4** delivers `database.py`. **P1** gets basic WebSocket chat working using the envelope format, with a DB stub if needed.
2. **P3** builds the chat page on top of WebSocket. **P4** builds login and registration. **P2** builds the metrics module and starts long-polling.
3. **P1** adds acks, offline sync and heartbeat. **P3** adds dedupe, resend and auto-reconnect. **P4** adds groups. **P2** finishes long-polling and the dashboard.
4. **Everyone** runs the integration test on real phones (section 8), then **P2** runs the performance tests while everyone writes the report.
5. **Full rehearsal** with the same laptop, phones and hotspot as demo day. Set every phone's auto-lock to 10 minutes or more.

---

## 8. Team test checklist (what the TA will try)

- [ ] All phones join by URL, and the dashboard shows them all. One phone closes and rejoins.
- [ ] A silent phone doesn't delay others. A new device joins mid-chat without interrupting it. Two phones sending at the same moment both get through.
- [ ] A message goes around the circle A→B→C→D→A within about 1 s. A private chat never appears on a third phone.
- [ ] Phone B goes into airplane mode, A sends 3 numbered messages, then B turns its network back on **without touching the app**. All 3 appear, with no gaps and no repeats.
- [ ] A message full of Arabic text, quotes, `{}`, `|`, `\`, a typed `\n` and `\t`, and multiple lines arrives exactly as typed. A fast burst arrives as separate messages.
- [ ] Separate chat logs per user, and everything is usable on a phone.
- [ ] The dashboard shows 2 or more metrics that update live when phones connect or send.
- [ ] A phone is closed or goes into airplane mode mid-chat. The server keeps running, the others keep chatting, and the count drops within about 10 s.
- [ ] Everything above also works on long-polling, including the airplane-mode reconnect.
- [ ] Register and log in work, a wrong password is rejected, and passwords are hashed in the DB.
- [ ] Logging in on a second device shows the full history. Restarting the server loses nothing.
- [ ] A group of 3+ members: everyone receives each message, an offline member gets every missed group message exactly once, and group messages stay out of one-to-one chats.

---

## 9. Notes for AI assistants helping a team member

- Follow section 5 exactly: the envelope fields, the endpoint paths, the function names and signatures, the table names. Other members' code depends on them.
- Only write code in the files your person owns (section 3). If you need something from someone else's module, call the documented interface instead of re-implementing it.
- Keep code simple, commented and split by responsibility. The student must be able to explain every line in a 1-minute oral answer, so avoid clever or unusual patterns.
- Don't add frameworks (React, Socket.IO, ORMs, etc.) beyond the stack in section 2.
- Never use `innerHTML` for message text, and never build message strings by hand. Use JSON.
