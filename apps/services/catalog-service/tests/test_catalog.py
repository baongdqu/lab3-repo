"""Unit tests for the catalog service and shared HTTP instrumentation."""

from __future__ import annotations

import sys
from pathlib import Path

SERVICE_DIR = Path(__file__).resolve().parents[1]
APPS_DIR = SERVICE_DIR.parents[1]
for entry in (str(SERVICE_DIR), str(APPS_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)
# All three services deliberately have a package named "app". When pytest
# collects them in one process, drop a previously imported service package so
# this module imports its own service.
for _name in list(sys.modules):
    if _name == "app" or _name.startswith("app."):
        del sys.modules[_name]

from fastapi.testclient import TestClient  # noqa: E402

from app.main import create_app  # noqa: E402


def test_health_ready_and_index() -> None:
    with TestClient(create_app(version="test")) as client:
        assert client.get("/health").json() == {"status": "ok", "service": "catalog-service"}
        assert client.get("/ready").json() == {"status": "ready", "service": "catalog-service"}
        assert client.get("/").json()["service"] == "catalog-service"


def test_products_filter_and_not_found() -> None:
    with TestClient(create_app(version="test")) as client:
        all_products = client.get("/products").json()
        assert all_products["total"] == 4
        keyboards = client.get("/products", params={"category": "keyboard"}).json()
        assert keyboards["total"] == 2
        assert all(item["category"] == "keyboard" for item in keyboards["items"])
        assert client.get("/products", params={"q": "k8"}).json()["items"][0]["name"] == "Keychron K8 Pro"
        assert client.get("/products/1").json()["name"] == "Keychron K8 Pro"
        assert client.get("/products/9999").status_code == 404


def test_metrics_cover_method_route_status_and_latency() -> None:
    with TestClient(create_app(version="test")) as client:
        client.get("/health")
        client.get("/products/9999")
        first = client.get("/metrics")
        second = client.get("/metrics")

        assert first.status_code == 200
        assert first.headers["content-type"].startswith("text/plain")
        assert first.text == second.text
        assert 'http_requests_total{method="GET",route="/health",status="200"} 1.0' in first.text
        assert 'http_requests_total{method="GET",route="/products/{product_id}",status="404"} 1.0' in first.text
        assert "http_request_duration_seconds_bucket{" in first.text
        assert 'app_info{service="catalog-service",version="test"} 1.0' in first.text
        # Scraping /metrics itself must not be counted as application traffic.
        assert 'route="/metrics"' not in first.text


def test_fail_rate_injects_500_but_keeps_operational_probes_healthy() -> None:
    with TestClient(create_app(version="test", fail_rate=1.0)) as client:
        response = client.get("/products")
        assert response.status_code == 500
        assert response.json()["error"]["code"] == "INJECTED_FAILURE"
        assert response.headers["X-Request-Id"]
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200
        metrics = client.get("/metrics").text
        assert 'http_requests_total{method="GET",route="/products",status="500"} 1.0' in metrics


def test_unknown_path_uses_bounded_unmatched_label() -> None:
    with TestClient(create_app(version="test")) as client:
        assert client.get("/does/not/exist/12345").status_code == 404
        metrics = client.get("/metrics").text
        assert 'route="unmatched"' in metrics
        assert "/does/not/exist/12345" not in metrics
