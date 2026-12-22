"""Sustained load test: moderate concurrency over extended duration.

Captures memory/CPU stats via docker at intervals to check for leaks.
Usage:
    python scripts/load-test-sustained.py [--duration 300] [--concurrency 10]
"""
import asyncio
import subprocess
import sys
import time
import httpx
import json
from datetime import datetime, timezone

API_URL = "http://localhost:8000"
DEFAULT_DURATION = 300  # seconds (5 minutes)
DEFAULT_CONCURRENCY = 10
SAMPLE_INTERVAL = 30   # docker stats sampling interval (seconds)
CONTAINER_NAME = "anubis-api"


async def run_request(client: httpx.AsyncClient, url: str) -> tuple[int, float]:
    t0 = time.monotonic()
    try:
        resp = await client.get(url, timeout=5.0)
        return resp.status_code, time.monotonic() - t0
    except Exception:
        return 0, time.monotonic() - t0


def get_docker_stats(container: str) -> dict:
    """Sample docker container memory and CPU usage."""
    try:
        result = subprocess.run(
            ["docker", "stats", container, "--no-stream", "--format",
             "{{.CPUPerc}},{{.MemUsage}},{{.MemPerc}}"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode != 0:
            return {"error": result.stderr.strip()}
        parts = result.stdout.strip().split(",")
        if len(parts) >= 3:
            return {
                "cpu_perc": parts[0].strip(),
                "mem_usage": parts[1].strip(),
                "mem_perc": parts[2].strip(),
            }
    except Exception as e:
        return {"error": str(e)}
    return {}


async def sustained_load(duration: int, concurrency: int) -> dict:
    """Run sustained load at given concurrency for the given duration."""
    endpoints = [
        f"{API_URL}/health/live",
        f"{API_URL}/health/ready",
        f"{API_URL}/v1/status",
    ]

    results = []
    stat_samples = []
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)

    t_start = time.monotonic()
    next_stat = t_start + SAMPLE_INTERVAL

    # Initial stats sample
    stat_samples.append({
        "t": 0,
        "label": "baseline",
        **get_docker_stats(CONTAINER_NAME),
    })

    request_count = 0
    async with httpx.AsyncClient(limits=limits) as client:
        # Warmup
        await asyncio.gather(*[run_request(client, endpoints[0]) for _ in range(5)])

        while (time.monotonic() - t_start) < duration:
            batch = [
                run_request(client, endpoints[request_count % len(endpoints)])
                for _ in range(concurrency)
            ]
            batch_results = await asyncio.gather(*batch)
            results.extend(batch_results)
            request_count += len(batch_results)

            now = time.monotonic()
            if now >= next_stat:
                elapsed = now - t_start
                sample = get_docker_stats(CONTAINER_NAME)
                sample["t"] = int(elapsed)
                sample["label"] = f"t+{int(elapsed)}s"
                stat_samples.append(sample)
                next_stat = now + SAMPLE_INTERVAL
                total = len(results)
                ok = sum(1 for s, _ in results if s == 200)
                print(f"  [{int(elapsed):4d}s] requests={total} ok={ok} cpu={sample.get('cpu_perc','?')} mem={sample.get('mem_usage','?')}")

            await asyncio.sleep(0.05)  # small yield

    elapsed = time.monotonic() - t_start

    # Final stats sample
    final_stats = get_docker_stats(CONTAINER_NAME)
    final_stats["t"] = int(elapsed)
    final_stats["label"] = "final"
    stat_samples.append(final_stats)

    return {"results": results, "stat_samples": stat_samples, "elapsed": elapsed}


def main():
    duration = DEFAULT_DURATION
    concurrency = DEFAULT_CONCURRENCY
    for i, arg in enumerate(sys.argv[1:]):
        if arg == "--duration" and i + 1 < len(sys.argv) - 1:
            duration = int(sys.argv[i + 2])
        if arg == "--concurrency" and i + 1 < len(sys.argv) - 1:
            concurrency = int(sys.argv[i + 2])

    print(f"Sustained load test: {duration}s duration, {concurrency} concurrent")
    print(f"Target: {API_URL}")
    print(f"Stats sampled every {SAMPLE_INTERVAL}s from container: {CONTAINER_NAME}")
    print("=" * 60)

    data = asyncio.run(sustained_load(duration, concurrency))
    results = data["results"]
    stat_samples = data["stat_samples"]
    elapsed = data["elapsed"]

    statuses = [r[0] for r in results]
    latencies = sorted([r[1] * 1000 for r in results if r[0] != 0])

    ok = sum(1 for s in statuses if s == 200)
    err = sum(1 for s in statuses if s not in (200, 0))
    timeout = sum(1 for s in statuses if s == 0)
    total = len(results)
    rps = total / elapsed if elapsed > 0 else 0
    error_rate = (err + timeout) / total * 100 if total > 0 else 0

    n = len(latencies)
    p50 = latencies[int(n * 0.50)] if n else 0
    p95 = latencies[int(n * 0.95)] if n else 0
    p99 = latencies[int(n * 0.99)] if n else 0

    print()
    print("=" * 60)
    print("RESULTS SUMMARY")
    print("=" * 60)
    print(f"Duration:      {elapsed:.1f}s ({duration}s target)")
    print(f"Total requests:{total}")
    print(f"Throughput:    {rps:.1f} RPS")
    print(f"OK (200):      {ok} ({ok/total*100:.1f}%)")
    print(f"Errors:        {err}")
    print(f"Timeouts:      {timeout}")
    print(f"Error rate:    {error_rate:.2f}%")
    print(f"Latency p50:   {p50:.0f}ms")
    print(f"Latency p95:   {p95:.0f}ms")
    print(f"Latency p99:   {p99:.0f}ms")
    print(f"Latency max:   {latencies[-1]:.0f}ms" if latencies else "")
    print()
    print("RESOURCE USAGE OVER TIME")
    print("-" * 60)
    for s in stat_samples:
        cpu = s.get("cpu_perc", "?")
        mem = s.get("mem_usage", "?")
        mem_p = s.get("mem_perc", "?")
        print(f"  {s.get('label', '?'):12s}  CPU={cpu:10s}  MEM={mem:20s}  ({mem_p})")

    # Extract memory usage numbers for leak detection
    mem_percents = []
    for s in stat_samples:
        mp = s.get("mem_perc", "")
        if mp and mp.endswith("%"):
            try:
                mem_percents.append(float(mp.rstrip("%")))
            except ValueError:
                pass

    print()
    if mem_percents and len(mem_percents) >= 2:
        delta = mem_percents[-1] - mem_percents[0]
        print(f"Memory delta (end vs baseline): {delta:+.2f}%")
        if abs(delta) < 5.0:
            print("PASS: Memory stable (< 5% growth)")
        else:
            print(f"WARN: Memory grew {delta:.1f}% — check for leaks")

    cpu_values = []
    for s in stat_samples:
        cp = s.get("cpu_perc", "")
        if cp and cp.endswith("%"):
            try:
                cpu_values.append(float(cp.rstrip("%")))
            except ValueError:
                pass
    if cpu_values:
        max_cpu = max(cpu_values)
        avg_cpu = sum(cpu_values) / len(cpu_values)
        print(f"CPU max: {max_cpu:.1f}%  avg: {avg_cpu:.1f}%")
        if max_cpu < 80.0:
            print("PASS: CPU < 80% under sustained load")
        else:
            print(f"WARN: CPU peaked at {max_cpu:.1f}% — may need scaling")

    print()
    if error_rate < 1.0 and p95 < 200 and (not cpu_values or max(cpu_values) < 80.0):
        print("OVERALL: PASS")
    else:
        print("OVERALL: WARN — review metrics above")


if __name__ == "__main__":
    main()
