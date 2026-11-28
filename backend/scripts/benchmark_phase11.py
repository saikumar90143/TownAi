"""Repeatable Phase 11 before-and-after API latency benchmark against live PostGIS + Redis.

Measures p50 / p95 / p99 latencies across 40 iterations per endpoint:
- Baseline ("Before"): uncached direct DB queries (Redis disabled).
- Optimized ("After"): Phase 11 composite indexes + Redis response cache enabled.
"""

import asyncio
import os
import statistics
from time import perf_counter

from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.core.database import db_manager
from app.core.redis import redis_manager
from app.main import create_app


def _pct(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 2)


async def _measure_suite(
    client: AsyncClient, endpoints: list[str], iterations: int = 40
) -> dict[str, dict[str, float]]:
    results: dict[str, dict[str, float]] = {}
    for ep in endpoints:
        samples: list[float] = []
        for _ in range(iterations):
            t0 = perf_counter()
            res = await client.get(ep)
            elapsed_ms = (perf_counter() - t0) * 1000.0
            assert res.status_code == 200, f"{ep} returned {res.status_code}"
            samples.append(elapsed_ms)
        results[ep] = {
            "p50_ms": _pct(samples, 50),
            "p95_ms": _pct(samples, 95),
            "p99_ms": _pct(samples, 99),
            "mean_ms": round(statistics.mean(samples), 2),
        }
    return results


async def main() -> None:
    db_url = os.environ["TEST_DATABASE_URL"]
    redis_url = os.environ.get("TEST_REDIS_URL", "")
    endpoints = [
        "/api/v1/towns",
        "/api/v1/categories",
        "/api/v1/towns/sample-town-alpha/categories/tree",
        "/api/v1/towns/sample-town-alpha/search?q=clinic&page=1&page_size=20",
    ]

    # 1. Baseline (Before caching — direct PostgreSQL/PostGIS queries)
    cfg_before = Settings(app_env="test", database_url=db_url, redis_url="")
    app_before = create_app(cfg_before)
    db_manager.init(cfg_before)
    redis_manager._client = None
    async with AsyncClient(transport=ASGITransport(app=app_before), base_url="http://bench") as c:
        # Warmup 2 calls for connection pool
        for ep in endpoints:
            await c.get(ep)
        before = await _measure_suite(c, endpoints)
    await db_manager.close()

    # 2. Optimized (After — with live Redis caching + composite indexes)
    cfg_after = Settings(app_env="test", database_url=db_url, redis_url=redis_url)
    app_after = create_app(cfg_after)
    db_manager.init(cfg_after)
    redis_manager.init(cfg_after)
    async with AsyncClient(transport=ASGITransport(app=app_after), base_url="http://bench") as c:
        # Prime cache with 1 call per endpoint
        for ep in endpoints:
            await c.get(ep)
        after = await _measure_suite(c, endpoints)
    await redis_manager.close()
    await db_manager.close()

    print(
        "| Endpoint | Before p50 (ms) | Before p95 (ms) | After p50 (ms) "
        "| After p95 (ms) | p95 Speedup |"
    )
    print("|---|---:|---:|---:|---:|---:|")
    for ep in endpoints:
        b = before[ep]
        a = after[ep]
        speedup = round(b["p95_ms"] / a["p95_ms"], 2) if a["p95_ms"] > 0 else 0.0
        row = (
            f"| `{ep}` | {b['p50_ms']} | {b['p95_ms']} "
            f"| {a['p50_ms']} | {a['p95_ms']} | {speedup}x |"
        )
        print(row)


if __name__ == "__main__":
    asyncio.run(main())
