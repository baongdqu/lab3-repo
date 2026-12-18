"""Prometheus HTTP metrics and fault injection shared by the demo services.

Each service builds its own CollectorRegistry. This keeps the metrics isolated
when several FastAPI applications are created inside one pytest process.
"""

from __future__ import annotations

import asyncio
import logging
import random
import time
import uuid
from typing import Callable

from fastapi import FastAPI, Request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    Info,
    generate_latest,
)
from starlette.responses import JSONResponse, Response
from starlette.routing import Match

OPERATIONAL_PATHS = frozenset({"/health", "/ready"})
METRICS_PATH = "/metrics"
logger = logging.getLogger(__name__)


class HttpMetrics:
    """Metrics owned by one service instance."""

    def __init__(self, service_name: str, version: str) -> None:
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "http_requests_total",
            "Total HTTP requests handled by the service.",
            ["method", "route", "status"],
            registry=self.registry,
        )
        self.duration = Histogram(
            "http_request_duration_seconds",
            "HTTP request latency in seconds.",
            ["method", "route"],
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
            registry=self.registry,
        )
        self.info = Info(
            "app",
            "Static information about this service build.",
            registry=self.registry,
        )
        self.info.info({"service": service_name, "version": version})

    def render(self) -> Response:
        return Response(
            content=generate_latest(self.registry),
            media_type=CONTENT_TYPE_LATEST,
        )


def _route_template(request: Request) -> str:
    """Return a bounded route label instead of a raw URL path."""

    route = request.scope.get("route")
    if route is not None:
        path = getattr(route, "path", None)
        return path or getattr(route, "name", "unknown")

    for candidate in getattr(request.app, "routes", ()):
        try:
            match, _ = candidate.matches(request.scope)
        except Exception:  # pragma: no cover - defensive for exotic routes
            continue
        if match is Match.FULL:
            return getattr(candidate, "path", None) or "unknown"
    return "unmatched"


def instrument_app(
    app: FastAPI,
    *,
    service_name: str,
    version: str,
    fail_rate: float = 0.0,
    slow_ms: int = 0,
    rand: Callable[[], float] = random.random,
) -> HttpMetrics:
    """Attach HTTP counters, latency histogram, latency/failure injection.

    ``fail_rate`` and ``slow_ms`` only affect business endpoints, never the
    operational probes or the scrape endpoint. A scrape of /metrics is not
    counted as application traffic.
    """

    metrics = HttpMetrics(service_name, version)

    @app.middleware("http")
    async def observe_http(request: Request, call_next):
        if request.url.path == METRICS_PATH:
            return await call_next(request)

        started = time.perf_counter()
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        eligible = request.url.path not in OPERATIONAL_PATHS
        response: Response | None = None
        status_code = 500
        try:
            if eligible and slow_ms > 0:
                await asyncio.sleep(slow_ms / 1000.0)

            if eligible and fail_rate > 0 and rand() < fail_rate:
                response = JSONResponse(
                    status_code=500,
                    content={
                        "error": {
                            "code": "INJECTED_FAILURE",
                            "message": "Injected failure for the Lab 3 alert demo",
                        },
                        "request_id": request_id,
                    },
                )
            else:
                try:
                    response = await call_next(request)
                except Exception:
                    # An unhandled exception would otherwise escape this
                    # middleware before the counters run, hiding server errors
                    # from rate-based alerts. Record and return them uniformly.
                    logger.exception("Unhandled error while serving %s", request.url.path)
                    response = JSONResponse(
                        status_code=500,
                        content={
                            "error": {
                                "code": "INTERNAL_ERROR",
                                "message": "Internal server error",
                            },
                            "request_id": request_id,
                        },
                    )
            status_code = response.status_code
        finally:
            # Also record cancellation/failure paths even if no response exists.
            elapsed = time.perf_counter() - started
            route = _route_template(request)
            metrics.requests.labels(
                method=request.method,
                route=route,
                status=str(status_code),
            ).inc()
            metrics.duration.labels(
                method=request.method,
                route=route,
            ).observe(elapsed)
            if response is not None:
                response.headers["X-Request-Id"] = request_id
        return response

    return metrics
