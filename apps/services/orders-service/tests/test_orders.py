"""Unit tests for the orders service."""

from __future__ import annotations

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


def _mock_catalog(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/products/1":
        return httpx.Response(
            200,
            json={"id": 1, "name": "Keychron K8 Pro", "price": 2490000, "stock": 15},
        )
    return httpx.Response(404, json={"detail": "Product not found"})


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(_mock_catalog))


def test_create_and_list_order_uses_catalog_data() -> None:
    with TestClient(create_app(version="test", client=_client())) as client:
        created = client.post("/orders", json={"product_id": 1, "quantity": 2})
        assert created.status_code == 201
        assert created.json()["product_name"] == "Keychron K8 Pro"
        assert created.json()["total"] == 4980000
        assert created.json()["status"] == "PENDING"
        listed = client.get("/orders").json()
        assert listed["total"] == 1
        assert listed["items"][0]["id"] == 1


def test_invalid_or_unknown_product_returns_errors() -> None:
    with TestClient(create_app(version="test", client=_client())) as client:
        assert client.post("/orders", json={"product_id": 1, "quantity": 0}).status_code == 422
        missing = client.post("/orders", json={"product_id": 999, "quantity": 1})
        assert missing.status_code == 404
        assert missing.json()["detail"] == "Product not found"


def test_metrics_and_fault_injection() -> None:
    with TestClient(create_app(version="test", client=_client())) as client:
        client.post("/orders", json={"product_id": 1, "quantity": 1})
        metrics = client.get("/metrics").text
        assert 'http_requests_total{method="POST",route="/orders",status="201"} 1.0' in metrics
        assert "http_request_duration_seconds_bucket{" in metrics
        assert 'app_info{service="orders-service",version="test"} 1.0' in metrics

    with TestClient(create_app(version="test", client=_client(), fail_rate=1.0)) as client:
        assert client.post("/orders", json={"product_id": 1, "quantity": 1}).status_code == 500
        assert client.get("/health").status_code == 200


def test_catalog_unreachable_returns_502() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("catalog down", request=request)

    unreachable = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with TestClient(create_app(version="test", client=unreachable)) as client:
        response = client.post("/orders", json={"product_id": 1, "quantity": 1})
        assert response.status_code == 502
        assert "Catalog service unavailable" in response.json()["detail"]
