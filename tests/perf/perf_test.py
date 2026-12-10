

from __future__ import annotations

import argparse
import asyncio
import json
import secrets
import statistics
import time
from pathlib import Path

import httpx
import websockets

RESULTS_FILE = Path(__file__).resolve().parent / "results" / "results.md"


# =============================================================================
# Accounts
# =============================================================================

async def get_token(http: httpx.AsyncClient, username: str) -> str:
    """Register + log in through the API. With the test DB (USE_MEMORY_DB=True)
    and no auth routes, the username itself works as the token."""
    password = "perf-test-123"
    try:
        await http.post("/api/register", json={"username": username, "password": password})
        r = await http.post("/api/login", json={"username": username, "password": password})
        if r.status_code == 200 and r.json().get("token"):
            return r.json()["token"]
    except Exception:
        pass
    return username


async def create_group(http: httpx.AsyncClient, token: str, members: list[str]) -> str | None:
    try:
        r = await http.post("/api/groups", params={"token": token},
                            json={"name": "perf group", "members": members})
        if r.status_code == 200:
            return r.json().get("id")
    except Exception:
        pass
    return None


# =============================================================================
# Fake clients (same envelope format as the phones)
# =============================================================================

class Client:
    """Base: keeps the arrival time of every chat it receives, and acks it."""

    def __init__(self, username: str, token: str):
        self.username = username
        self.token = token
        self.arrivals: dict[str, float] = {}      # message id -> time received
        self.new_arrival = asyncio.Event()

    def on_envelope(self, env: dict) -> None:
        if env.get("type") == "chat" and env["id"] not in self.arrivals:
            self.arrivals[env["id"]] = time.perf_counter()
            self.new_arrival.set()

    async def wait_for(self, msg_id: str, timeout: float = 10) -> float:
        """Wait until message msg_id has arrived; returns its arrival time."""
        end = time.perf_counter() + timeout
        while msg_id not in self.arrivals:
            remaining = end - time.perf_counter()
            if remaining <= 0:
                raise TimeoutError(f"{self.username} never got {msg_id}")
            self.new_arrival.clear()
            try:
                await asyncio.wait_for(self.new_arrival.wait(), remaining)
            except asyncio.TimeoutError:
                pass
        return self.arrivals[msg_id]

    @staticmethod
    def chat(to: str, chat_type: str = "direct", body: str = "perf test message") -> dict:
        return {"type": "chat", "id": "perf-" + secrets.token_hex(6), "to": to,
                "chat_type": chat_type, "body": body, "ts": int(time.time() * 1000)}


class WSClient(Client):
    async def start(self, ws_url: str) -> None:
        self.ws = await websockets.connect(f"{ws_url}/ws?token={self.token}")
        self.task = asyncio.create_task(self._receive())

    async def _receive(self) -> None:
        try:
            async for text in self.ws:
                env = json.loads(text)
                if env.get("type") == "ping":
                    await self.ws.send('{"type": "pong"}')
                    continue
                self.on_envelope(env)
                if env.get("type") == "chat":
                    await self.ws.send(json.dumps({"type": "ack", "id": env["id"]}))
        except websockets.ConnectionClosed:
            pass

    async def send(self, env: dict) -> None:
        await self.ws.send(json.dumps(env, ensure_ascii=False))

    async def stop(self) -> None:
        self.task.cancel()
        await self.ws.close()


class LongPollClient(Client):
    async def start(self, http_url: str) -> None:
        self.http = httpx.AsyncClient(base_url=http_url, timeout=15)
        self.running = True
        self.task = asyncio.create_task(self._poll_loop())
        await asyncio.sleep(0.3)                      # let the first poll register us

    async def _poll_loop(self) -> None:
        while self.running:
            try:
                r = await self.http.get("/lp/poll", params={"token": self.token})
                for env in r.json():
                    self.on_envelope(env)
                    if env.get("type") == "chat":
                        asyncio.create_task(self.send({"type": "ack", "id": env["id"]}))
            except Exception:
                await asyncio.sleep(0.5)

    async def send(self, env: dict) -> None:
        await self.http.post("/lp/send", params={"token": self.token}, json=env)

    async def stop(self) -> None:
        self.running = False
        self.task.cancel()
        await self.http.aclose()


# =============================================================================
# Helpers
# =============================================================================

def summary(latencies_ms: list[float]) -> dict:
    s = sorted(latencies_ms)
    return {
        "n": len(s),
        "avg": statistics.mean(s),
        "median": statistics.median(s),
        "p95": s[min(len(s) - 1, int(len(s) * 0.95))],
        "min": s[0],
        "max": s[-1],
    }


def table(title: str, headers: list[str], rows: list[list]) -> str:
    """Markdown table (also readable in the terminal)."""
    lines = [f"### {title}", "", "| " + " | ".join(headers) + " |",
             "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(f"{v:.1f}" if isinstance(v, float) else str(v)
                                        for v in row) + " |")
    return "\n".join(lines) + "\n"


async def make_clients(kind, count, args, http, prefix):
    run_id = secrets.token_hex(3)
    clients = []
    for i in range(count):
        name = f"{prefix}{i}_{run_id}"
        token = await get_token(http, name)
        client = kind(name, token)
        await client.start(args.ws_url if kind is WSClient else args.http_url)
        clients.append(client)
    await asyncio.sleep(0.5)
    return clients


async def one_way_latency(sender: Client, receivers: list[Client], env: dict) -> float:
    """Send one message; time until the LAST receiver has it (ms)."""
    t0 = time.perf_counter()
    await sender.send(env)
    arrivals = [await r.wait_for(env["id"]) for r in receivers]
    return (max(arrivals) - t0) * 1000


# =============================================================================
# Tests
# =============================================================================

async def test_protocols(args, http) -> str:
    rows = []
    for label, kind in (("WebSocket", WSClient), ("Long-polling", LongPollClient)):
        a, b = await make_clients(kind, 2, args, http, "p" + label[0].lower())
        lat = []
        for _ in range(args.samples):
            lat.append(await one_way_latency(a, [b], Client.chat(b.username)))
            await asyncio.sleep(0.05)
        await a.stop(); await b.stop()
        s = summary(lat)
        rows.append([label, s["n"], s["avg"], s["median"], s["p95"], s["min"], s["max"]])
        print(f"  {label}: avg {s['avg']:.1f} ms")
    return table("1. Protocol comparison: one-way latency (ms)",
                 ["Protocol", "Samples", "Avg", "Median", "p95", "Min", "Max"], rows)


async def test_scalability(args, http) -> str:
    rows = []
    for n in (2, 5, 10, 20):
        clients = await make_clients(WSClient, n, args, http, f"s{n}_")
        per_client = max(args.samples // 2, 10)
        lat: list[float] = []

        async def sender(i: int):
            me, other = clients[i], clients[(i + 1) % n]      # each client -> the next one
            for _ in range(per_client):
                lat.append(await one_way_latency(me, [other], Client.chat(other.username)))

        t0 = time.perf_counter()
        await asyncio.gather(*(sender(i) for i in range(n)))
        elapsed = time.perf_counter() - t0
        for c in clients:
            await c.stop()
        s = summary(lat)
        rows.append([n, s["n"], s["avg"], s["p95"], s["n"] / elapsed])
        print(f"  {n} clients: avg {s['avg']:.1f} ms, {s['n'] / elapsed:.0f} msg/s")
    return table("2. Scalability over WebSocket (all clients sending at once)",
                 ["Clients", "Messages", "Avg latency (ms)", "p95 (ms)", "Throughput (msg/s)"], rows)


async def test_group_vs_direct(args, http) -> str:
    clients = await make_clients(WSClient, 5, args, http, "g")
    sender, others = clients[0], clients[1:]
    group_id = await create_group(http, sender.token, [c.username for c in others])
    if group_id is None:
        for c in clients:
            await c.stop()
        return "### 3. Group vs direct\n\nSkipped: POST /api/groups is not available yet.\n"
    await asyncio.sleep(0.3)

    direct, group = [], []
    for _ in range(args.samples):
        direct.append(await one_way_latency(sender, [others[0]], Client.chat(others[0].username)))
        group.append(await one_way_latency(sender, others, Client.chat(group_id, "group")))
        await asyncio.sleep(0.05)
    for c in clients:
        await c.stop()

    rows = []
    for label, lat in (("Direct (1 recipient)", direct), ("Group (4 recipients, until all have it)", group)):
        s = summary(lat)
        rows.append([label, s["n"], s["avg"], s["median"], s["p95"]])
        print(f"  {label}: avg {s['avg']:.1f} ms")
    return table("3. Additional feature: group vs direct message latency (ms)",
                 ["Message type", "Samples", "Avg", "Median", "p95"], rows)


async def main() -> None:
    parser = argparse.ArgumentParser(description="Chat server performance tests")
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--samples", type=int, default=30, help="messages per measurement (10+)")
    args = parser.parse_args()
    args.http_url = f"http://{args.host}:{args.port}"
    args.ws_url = f"ws://{args.host}:{args.port}"

    async with httpx.AsyncClient(base_url=args.http_url, timeout=10) as http:
        print("1. Protocol comparison...")
        part1 = await test_protocols(args, http)
        print("2. Scalability...")
        part2 = await test_scalability(args, http)
        print("3. Group vs direct...")
        part3 = await test_group_vs_direct(args, http)

    report = (f"## Performance results\n\nServer: {args.http_url} · "
              f"{time.strftime('%Y-%m-%d %H:%M')} · {args.samples} samples per measurement\n\n"
              + part1 + "\n" + part2 + "\n" + part3)
    print("\n" + report)
    RESULTS_FILE.parent.mkdir(exist_ok=True)
    RESULTS_FILE.write_text(report, encoding="utf-8")
    print(f"Saved to {RESULTS_FILE}")


if __name__ == "__main__":
    asyncio.run(main())
