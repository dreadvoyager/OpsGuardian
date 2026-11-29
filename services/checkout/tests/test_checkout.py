from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from services.checkout.src.config import CheckoutSettings
from services.checkout.src.main import CheckoutRequest, calculate_total, create_app


def settings(**overrides: object) -> CheckoutSettings:
    values: dict[str, object] = {
        "app_env": "test",
        "demo_mode": True,
        "checkout_service_name": "checkout-test",
        "checkout_environment": "sandbox",
        "checkout_version": "test-sha",
        "checkout_fault_mode": "none",
    }
    values.update(overrides)
    return CheckoutSettings(**values)


def test_absent_discount_is_zero_and_checkout_succeeds() -> None:
    response = TestClient(create_app(settings())).post(
        "/checkout",
        json={"sku": "demo-widget", "unit_price_cents": 1000, "quantity": 2},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["subtotal_cents"] == 2000
    assert body["discount_percent"] == "0"
    assert body["total_cents"] == 2000
    assert body["version"] == "test-sha"


def test_explicit_discount_is_preserved() -> None:
    payload = CheckoutRequest(
        sku="demo-widget", unit_price_cents=1000, quantity=2, discount_percent=Decimal("12.5")
    )
    discount, total = calculate_total(payload, settings())
    assert discount == Decimal("12.5")
    assert total == 1750


@pytest.mark.parametrize(
    "payload",
    [
        {"sku": "bad space", "unit_price_cents": 100, "quantity": 1},
        {"sku": "ok", "unit_price_cents": 0, "quantity": 1},
        {"sku": "ok", "unit_price_cents": 100, "quantity": 0},
        {"sku": "ok", "unit_price_cents": 100, "quantity": 1, "discount_percent": 101},
    ],
)
def test_invalid_checkout_input_is_rejected(payload: dict[str, object]) -> None:
    response = TestClient(create_app(settings())).post("/checkout", json=payload)
    assert response.status_code == 422


def test_fault_fixture_returns_sanitized_500() -> None:
    fault_settings = settings(checkout_fault_mode="absent_discount")
    response = TestClient(create_app(fault_settings)).post(
        "/checkout",
        headers={"x-request-id": "synthetic-request-1"},
        json={"sku": "demo-widget", "unit_price_cents": 1000, "quantity": 1},
    )
    assert response.status_code == 500
    assert response.json() == {
        "code": "CHECKOUT_FAILED",
        "request_id": "synthetic-request-1",
    }
    assert "discount" not in response.text
    assert "TypeError" not in response.text


def test_fault_fixture_is_forbidden_outside_explicit_demo() -> None:
    with pytest.raises(ValueError, match="fault fixtures require"):
        CheckoutSettings(
            app_env="production", demo_mode=False, checkout_fault_mode="absent_discount"
        )


def test_metrics_include_business_request_and_exclude_health_route() -> None:
    metric_settings = settings(checkout_service_name="metrics-test-service")
    client = TestClient(create_app(metric_settings))
    client.get("/health/live")
    client.post(
        "/checkout",
        json={"sku": "demo-widget", "unit_price_cents": 1000, "quantity": 1},
    )
    response = client.get("/metrics/")
    assert response.status_code == 200
    text = response.text
    assert 'service="metrics-test-service"' in text
    assert 'route="/checkout"' in text
    assert 'status_class="2xx"' in text
    assert 'route="/health/live"' not in text
    assert "http_server_request_duration_seconds_bucket" in text
    assert 'version="test-sha"' in text


def test_unmatched_route_uses_bounded_metric_label() -> None:
    client = TestClient(create_app(settings(checkout_service_name="unmatched-test-service")))
    assert client.get("/arbitrary-user-controlled-path").status_code == 404
    metrics = client.get("/metrics/").text
    assert 'route="unmatched"' in metrics
    assert "arbitrary-user-controlled-path" not in metrics
