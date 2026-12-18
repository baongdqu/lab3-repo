"""Orders service: validates a product with catalog-service and stores orders."""

from __future__ import annotations

import asyncio
import itertools
import os
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from lab3common.metrics import instrument_app
from pydantic import BaseModel, Field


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


class OrderCreate(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(default=1, gt=0, le=100)


def create_app(
    *,
    version: str | None = None,
    fail_rate: float | None = None,
    slow_ms: int | None = None,
    client: httpx.AsyncClient | None = None,
    catalog_url: str | None = None,
) -> FastAPI:
    """Application factory used by uvicorn and the unit tests."""

    app_version = version if version is not None else os.getenv("APP_VERSION", "dev")
    catalog_base = (catalog_url or os.getenv("CATALOG_URL", "http://catalog-service:8000")).rstrip("/")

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

    app = FastAPI(title="NT548 Lab 3 - Orders Service", version=app_version, lifespan=lifespan)
    metrics = instrument_app(
        app,
        service_name="orders-service",
        version=app_version,
        fail_rate=max(0.0, min(1.0, fail_rate if fail_rate is not None else _env_float("FAIL_RATE", 0.0))),
        slow_ms=max(0, slow_ms if slow_ms is not None else _env_int("SLOW_MS", 0)),
    )
    orders: list[dict[str, Any]] = []
    next_id = itertools.count(1)
    lock = asyncio.Lock()

    @app.get("/")
    async def index() -> dict[str, Any]:
        return {
            "service": "orders-service",
            "version": app_version,
            "endpoints": ["/orders", "/health", "/ready", "/metrics"],
        }

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "orders-service"}

    @app.get("/ready")
    async def ready() -> dict[str, str]:
        return {"status": "ready", "service": "orders-service"}

    @app.get("/metrics")
    async def prometheus_metrics():
        return metrics.render()

    @app.get("/orders")
    async def list_orders() -> dict[str, Any]:
        return {"items": orders, "total": len(orders)}

    @app.post("/orders", status_code=201)
    async def create_order(payload: OrderCreate, request: Request):
        try:
            response = await request.app.state.client.get(f"{catalog_base}/products/{payload.product_id}")
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail="Catalog service unavailable") from exc

        if response.status_code == 404:
            raise HTTPException(status_code=404, detail="Product not found")
        if response.status_code >= 400:
            raise HTTPException(status_code=502, detail="Catalog service returned an error")

        product = response.json()
        async with lock:
            order_id = next(next_id)
            order = {
                "id": order_id,
                "product_id": payload.product_id,
                "product_name": product.get("name", "unknown"),
                "unit_price": product.get("price", 0),
                "quantity": payload.quantity,
                "total": product.get("price", 0) * payload.quantity,
                "status": "PENDING",
            }
            orders.append(order)
        return JSONResponse(status_code=201, content=order)

    return app


app = create_app()
