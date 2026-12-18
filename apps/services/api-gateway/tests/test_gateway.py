"""Contract tests for the API gateway proxy."""

from __future__ import annotations

import json
import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
APPS_DIR = SERVICE_DIR.parents[1]
for entry in (str(SERVICE_DIR), str(APPS_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)
# Isolate this service's package from the same-named package of other services.
for _name in list(sys.modules):
    if _name == "app" or _name.startswith("app."):
        del sys.modules[_name]

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402


def _mock_upstream(request: httpx.Request) -> httpx.Response:
    if request.url.host == "catalog":
        if request.url.path == "/products":
            return httpx.Response(200, json={"items": [{"id": 1}], "total": 1})
        return httpx.Response(404, json={"detail": "Product not found"})
    if request.url.host == "orders":
        if request.method == "POST":
            body = json.loads(request.content)
            return httpx.Response(201, json={"id": 1, **body})
        return httpx.Response(200, json={"items": [], "total": 0})
    return httpx.Response(500, json={"detail": "unexpected host"})


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(_mock_upstream))


def _app(**kwargs):
    return create_app(
        version="test",
        client=_client(),
        catalog_url="http://catalog:8000",
        orders_url="http://orders:8000",
        **kwargs,
    )


def test_gateway_proxies_catalog_and_orders() -> None:
    with TestClient(_app()) as client:
        products = client.get("/api/products", params={"category": "keyboard"})
        assert products.status_code == 200
        assert products.json()["total"] == 1
        assert client.get("/api/products/999").status_code == 404
        assert client.get("/api/orders").json()["items"] == []
        created = client.post("/api/orders", json={"product_id": 1, "quantity": 2})
        assert created.status_code == 201
        assert created.json()["product_id"] == 1


def test_gateway_health_and_metrics() -> None:
    with TestClient(_app()) as client:
        assert client.get("/health").json() == {"status": "ok", "service": "api-gateway"}
        client.get("/api/products")
        client.get("/api/products/999")
        metrics = client.get("/metrics").text
        assert 'http_requests_total{method="GET",route="/api/products",status="200"} 1.0' in metrics
        assert 'http_requests_total{method="GET",route="/api/products/{product_id}",status="404"} 1.0' in metrics
        assert "http_request_duration_seconds_bucket{" in metrics
        assert 'app_info{service="api-gateway",version="test"} 1.0' in metrics


def test_gateway_fault_injection_and_probe_exemption() -> None:
    with TestClient(_app(fail_rate=1.0, slow_ms=5)) as client:
        response = client.get("/api/products")
        assert response.status_code == 500
        assert response.json()["error"]["code"] == "INJECTED_FAILURE"
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200
        metrics = client.get("/metrics").text
        assert 'http_requests_total{method="GET",route="/api/products",status="500"} 1.0' in metrics


def test_gateway_returns_502_when_upstream_unreachable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("upstream down", request=request)

    unreachable = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with TestClient(create_app(version="test", client=unreachable)) as client:
        response = client.get("/api/products")
        assert response.status_code == 502
        assert response.json()["detail"] == "Upstream service unavailable"


def test_middleware_counts_unhandled_exceptions_as_500() -> None:
    from fastapi import FastAPI
    from lab3common.metrics import instrument_app

    crash_app = FastAPI()
    crash_metrics = instrument_app(crash_app, service_name="crash-test", version="test")

    @crash_app.get("/metrics")
    async def crash_metrics_endpoint():
        return crash_metrics.render()

    @crash_app.get("/boom")
    async def boom():
        raise RuntimeError("unexpected failure")

    with TestClient(crash_app, raise_server_exceptions=False) as client:
        response = client.get("/boom", headers={"x-request-id": "req-crash"})
        assert response.status_code == 500
        assert response.json()["error"]["code"] == "INTERNAL_ERROR"
        assert response.headers["X-Request-Id"] == "req-crash"
        metrics = client.get("/metrics").text
        assert (
            'http_requests_total{method="GET",route="/boom",status="500"} 1.0'
            in metrics
        )
        assert "http_request_duration_seconds_count{" in metrics
