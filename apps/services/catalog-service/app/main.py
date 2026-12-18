"""Catalog service: in-memory product catalogue with Prometheus metrics."""

from __future__ import annotations

import os
from typing import Any

from fastapi import FastAPI, HTTPException
from lab3common.metrics import instrument_app


PRODUCTS: list[dict[str, Any]] = [
    {
        "id": 1,
        "name": "Keychron K8 Pro",
        "category": "keyboard",
        "price": 2490000,
        "stock": 15,
    },
    {
        "id": 2,
        "name": "Akko 5075B Plus",
        "category": "keyboard",
        "price": 1890000,
        "stock": 8,
    },
    {
        "id": 3,
        "name": "Gateron Milky Yellow",
        "category": "switch",
        "price": 250000,
        "stock": 40,
    },
    {
        "id": 4,
        "name": "PBT Blue Samurai",
        "category": "keycap",
        "price": 790000,
        "stock": 12,
    },
]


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
) -> FastAPI:
    """Application factory used by uvicorn and the unit tests."""

    app_version = version if version is not None else os.getenv("APP_VERSION", "dev")
    app = FastAPI(title="NT548 Lab 3 - Catalog Service", version=app_version)
    metrics = instrument_app(
        app,
        service_name="catalog-service",
        version=app_version,
        fail_rate=max(0.0, min(1.0, fail_rate if fail_rate is not None else _env_float("FAIL_RATE", 0.0))),
        slow_ms=max(0, slow_ms if slow_ms is not None else _env_int("SLOW_MS", 0)),
    )

    @app.get("/")
    async def index() -> dict[str, Any]:
        return {
            "service": "catalog-service",
            "version": app_version,
            "endpoints": ["/products", "/products/{product_id}", "/health", "/ready", "/metrics"],
        }

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "catalog-service"}

    @app.get("/ready")
    async def ready() -> dict[str, str]:
        return {"status": "ready", "service": "catalog-service"}

    @app.get("/metrics")
    async def prometheus_metrics():
        return metrics.render()

    @app.get("/products")
    async def list_products(category: str | None = None, q: str | None = None) -> dict[str, Any]:
        items = PRODUCTS
        if category:
            items = [p for p in items if p["category"] == category]
        if q:
            needle = q.lower()
            items = [p for p in items if needle in p["name"].lower()]
        return {"items": items, "total": len(items)}

    @app.get("/products/{product_id}")
    async def get_product(product_id: int) -> dict[str, Any]:
        for product in PRODUCTS:
            if product["id"] == product_id:
                return product
        raise HTTPException(status_code=404, detail="Product not found")

    return app


app = create_app()
