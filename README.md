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
   uvicorn server.main:app --host 0.0.0.0 --port 8000
   ```
2. Find the laptop's IP address (`ipconfig` on Windows, `ifconfig` on Mac/Linux).
3. Connect the phones to the same Wi-Fi or hotspot as the laptop.
4. On each phone, open `http://<laptop-ip>:8000`.
5. To see the metrics dashboard, open `http://<laptop-ip>:8000/dashboard.html`.

If the phones can't connect:
- Allow port 8000 through the laptop's firewall.
- Make sure the hotspot doesn't block devices from reaching each other ("client isolation").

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
| Person 1 — _name_ | Server core and Protocol A (WebSocket) |
| Person 2 — _name_ | Protocol B (long-polling), metrics, performance evaluation |
| Person 3 — _name_ | Client chat app |
| Person 4 — _name_ | Registration and database, group chat |

### Server core and WebSocket — Person 1
_TODO_

### Long-polling, metrics and performance — Person 2
_TODO_

### Client chat app — Person 3
_TODO_

### Registration, database and group chat — Person 4
_TODO_
