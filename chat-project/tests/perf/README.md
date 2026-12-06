# Performance tests — Owner: Person 2

Scripts that act as fake clients (using `websockets` and `httpx`) to measure:

1. Latency: WebSocket vs long-polling
2. Scalability: 2 / 5 / 10 / 20 clients
3. Group vs direct message latency

Each test: 10+ samples, results saved as tables/charts, with a short explanation.
