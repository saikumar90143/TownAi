"""In-process sliding-window API latency/error metrics and RUM Web Vitals collector."""

from collections import defaultdict, deque
from dataclasses import dataclass

MAX_SAMPLES_PER_KEY = 500
SLOW_REQUEST_THRESHOLD_MS = 300.0


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 2)


@dataclass(slots=True)
class RouteStats:
    route: str
    requests: int
    errors: int
    error_rate: float
    p50_ms: float
    p95_ms: float
    p99_ms: float


@dataclass(slots=True)
class WebVitalStats:
    metric: str
    samples: int
    p75: float
    target: float
    within_target: bool


WEB_VITAL_TARGETS: dict[str, float] = {
    "LCP": 2500.0,
    "INP": 200.0,
    "CLS": 0.1,
    "FCP": 1800.0,
    "TTFB": 800.0,
}


class PerformanceMetricsRegistry:
    """Tracks bounded per-route API latency/error rates and anonymized Core Web Vitals."""

    def __init__(self) -> None:
        self._latencies: dict[str, deque[float]] = defaultdict(
            lambda: deque(maxlen=MAX_SAMPLES_PER_KEY)
        )
        self._counts: dict[str, int] = defaultdict(int)
        self._errors: dict[str, int] = defaultdict(int)
        self._vitals: dict[str, deque[float]] = defaultdict(
            lambda: deque(maxlen=MAX_SAMPLES_PER_KEY)
        )

    def record_request(self, route: str, duration_ms: float, status_code: int) -> None:
        self._latencies[route].append(duration_ms)
        self._counts[route] += 1
        if status_code >= 500:
            self._errors[route] += 1

    def record_web_vital(self, metric: str, value: float) -> None:
        key = metric.upper()
        if key in WEB_VITAL_TARGETS and value >= 0:
            self._vitals[key].append(value)

    def snapshot(self) -> dict[str, object]:
        routes: list[dict[str, object]] = []
        all_latencies: list[float] = []
        total_requests = 0
        total_errors = 0

        for route, samples in sorted(self._latencies.items()):
            vals = list(samples)
            all_latencies.extend(vals)
            count = self._counts[route]
            errs = self._errors[route]
            total_requests += count
            total_errors += errs
            routes.append(
                {
                    "route": route,
                    "requests": count,
                    "errors": errs,
                    "error_rate": round(errs / count, 4) if count else 0.0,
                    "p50_ms": _percentile(vals, 50),
                    "p95_ms": _percentile(vals, 95),
                    "p99_ms": _percentile(vals, 99),
                }
            )

        vitals: list[dict[str, object]] = []
        for name, target in WEB_VITAL_TARGETS.items():
            vals = list(self._vitals.get(name, ()))
            p75 = _percentile(vals, 75)
            vitals.append(
                {
                    "metric": name,
                    "samples": len(vals),
                    "p75": p75,
                    "target": target,
                    "within_target": (p75 <= target) if vals else True,
                }
            )

        return {
            "total_requests": total_requests,
            "total_errors": total_errors,
            "error_rate": round(total_errors / total_requests, 4) if total_requests else 0.0,
            "overall_p50_ms": _percentile(all_latencies, 50),
            "overall_p95_ms": _percentile(all_latencies, 95),
            "overall_p99_ms": _percentile(all_latencies, 99),
            "api_p95_target_ms": SLOW_REQUEST_THRESHOLD_MS,
            "routes": routes,
            "web_vitals": vitals,
        }

    def reset(self) -> None:
        self._latencies.clear()
        self._counts.clear()
        self._errors.clear()
        self._vitals.clear()


metrics_registry = PerformanceMetricsRegistry()
