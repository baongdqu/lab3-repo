"""API gateway: public entry point that fans out to catalog and orders."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request
from lab3common.metrics import instrument_app
from starlette.responses import Response


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def create_app(
    *,
    version: str | None = None,
    fail_rate: float | None = None,
    slow_ms: int | None = None,
    client: httpx.AsyncClient | None = None,
    catalog_url: str | None = None,
    orders_url: str | None = None,
) -> FastAPI:
    """Application factory used by uvicorn and the unit tests."""

    app_version = version if version is not None else os.getenv("APP_VERSION", "dev")
    catalog_base = (catalog_url or os.getenv("CATALOG_URL", "http://catalog-service:8000")).rstrip("/")
    orders_base = (orders_url or os.getenv("ORDERS_URL", "http://orders-service:8000")).rstrip("/")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        owns_client = client is None
        if owns_client:
            app.state.client = httpx.AsyncClient(timeout=3.0, trust_env=False)
        else:
            app.state.client = client
        try:
            yield
        finally:
            if owns_client:
                await app.state.client.aclose()

    app = FastAPI(title="NT548 Lab 3 - API Gateway", version=app_version, lifespan=lifespan)
    metrics = instrument_app(
        app,
        service_name="api-gateway",
        version=app_version,
        fail_rate=max(0.0, min(1.0, fail_rate if fail_rate is not None else _env_float("FAIL_RATE", 0.0))),
        slow_ms=max(0, slow_ms if slow_ms is not None else _env_int("SLOW_MS", 0)),
    )

    async def proxy(request: Request, method: str, base: str, path: str) -> Response:
        kwargs: dict[str, Any] = {"params": list(request.query_params.multi_items())}
        if method in {"POST", "PUT", "PATCH"}:
            kwargs["content"] = await request.body()
            content_type = request.headers.get("content-type")
            if content_type:
                kwargs["headers"] = {"content-type": content_type}
        try:
            upstream = await request.app.state.client.request(method, f"{base}{path}", **kwargs)
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail="Upstream service unavailable") from exc
        return Response(
            content=upstream.content,
            status_code=upstream.status_code,
            media_type=upstream.headers.get("content-type"),
        )

    @app.get("/")
    async def index() -> dict[str, Any]:
        return {
            "service": "api-gateway",
            "version": app_version,
            "endpoints": ["/api/products", "/api/products/{product_id}", "/api/orders", "/health", "/ready", "/metrics"],
        }

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "api-gateway"}

    @app.get("/ready")
    async def ready() -> dict[str, str]:
        return {"status": "ready", "service": "api-gateway"}

    @app.get("/metrics")
    async def prometheus_metrics():
        return metrics.render()

    @app.get("/api/products")
    async def list_products(request: Request) -> Response:
        return await proxy(request, "GET", catalog_base, "/products")

    @app.get("/api/products/{product_id}")
    async def get_product(product_id: int, request: Request) -> Response:
        return await proxy(request, "GET", catalog_base, f"/products/{product_id}")

    @app.get("/api/orders")
    async def list_orders(request: Request) -> Response:
        return await proxy(request, "GET", orders_base, "/orders")

    @app.post("/api/orders")
    async def create_order(request: Request) -> Response:
        return await proxy(request, "POST", orders_base, "/orders")

    return app


app = create_app()
