"""Quick load test: concurrent requests against the API to check stability."""
import asyncio
import time
import httpx

API_URL = "http://localhost:8000"
CONCURRENT = 50
TOTAL = 500

async def run_request(client: httpx.AsyncClient, url: str) -> tuple[int, float]:
    t0 = time.monotonic()
    try:
        resp = await client.get(url, timeout=5.0)
        return resp.status_code, time.monotonic() - t0
    except Exception as e:
        return 0, time.monotonic() - t0

async def main():
    endpoints = [
        f"{API_URL}/health/live",
        f"{API_URL}/health/ready",
        f"{API_URL}/v1/status",
    ]

    results = []
    limits = httpx.Limits(max_connections=CONCURRENT, max_keepalive_connections=CONCURRENT)
    async with httpx.AsyncClient(limits=limits) as client:
        # Warmup
        await asyncio.gather(*[run_request(client, endpoints[0]) for _ in range(10)])

        # Load test
        t_start = time.monotonic()
        tasks = []
        for i in range(TOTAL):
            tasks.append(run_request(client, endpoints[i % len(endpoints)]))
        results = await asyncio.gather(*tasks)
        elapsed = time.monotonic() - t_start

    statuses = [r[0] for r in results]
    latencies = sorted([r[1] * 1000 for r in results if r[0] != 0])

    ok = sum(1 for s in statuses if s == 200)
    err = sum(1 for s in statuses if s not in (200, 0))
    timeout = sum(1 for s in statuses if s == 0)

    rps = TOTAL / elapsed if elapsed > 0 else 0

    print(f"Requests: {TOTAL}  Elapsed: {elapsed:.1f}s  RPS: {rps:.0f}")
    print(f"OK: {ok}  Errors: {err}  Timeouts: {timeout}")
    if latencies:
        n = len(latencies)
        p50 = latencies[int(n * 0.50)]
        p95 = latencies[int(n * 0.95)]
        p99 = latencies[int(n * 0.99)]
        print(f"Latency p50={p50:.0f}ms  p95={p95:.0f}ms  p99={p99:.0f}ms  max={latencies[-1]:.0f}ms")
        error_rate = (err + timeout) / TOTAL * 100
        print(f"Error rate: {error_rate:.2f}%")
        if error_rate < 1.0 and p95 < 200:
            print("PASS: API stable under load (error_rate<1%, p95<200ms)")
        else:
            print("WARN: API did not pass SLO thresholds under load")

if __name__ == "__main__":
    asyncio.run(main())
