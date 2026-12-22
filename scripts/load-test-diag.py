"""Diagnostic load test: check what errors are occurring."""
import asyncio
import time
import httpx

API_URL = "http://localhost:8000"
CONCURRENT = 20
TOTAL = 100

async def run_request(client: httpx.AsyncClient, url: str) -> tuple[int, float, str]:
    t0 = time.monotonic()
    try:
        resp = await client.get(url, timeout=10.0)
        return resp.status_code, time.monotonic() - t0, ""
    except Exception as e:
        return 0, time.monotonic() - t0, str(e)[:80]

async def main():
    results = []
    limits = httpx.Limits(max_connections=CONCURRENT, max_keepalive_connections=CONCURRENT)
    async with httpx.AsyncClient(limits=limits) as client:
        t_start = time.monotonic()
        tasks = [run_request(client, f"{API_URL}/health/live") for _ in range(TOTAL)]
        results = await asyncio.gather(*tasks)
        elapsed = time.monotonic() - t_start

    statuses = {}
    errors = []
    latencies = []
    for status, lat, err in results:
        statuses[status] = statuses.get(status, 0) + 1
        latencies.append(lat * 1000)
        if status != 200:
            errors.append((status, err[:60]))

    latencies.sort()
    n = len(latencies)
    print(f"Requests: {TOTAL}  Elapsed: {elapsed:.1f}s  RPS: {TOTAL/elapsed:.0f}")
    print(f"Status distribution: {statuses}")
    if latencies:
        print(f"p50={latencies[n//2]:.0f}ms  p95={latencies[int(n*0.95)]:.0f}ms  max={latencies[-1]:.0f}ms")
    if errors[:5]:
        print("Sample errors:")
        for s, e in errors[:5]:
            print(f"  [{s}] {e}")

if __name__ == "__main__":
    asyncio.run(main())
