import json
from threading import Event
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from services.checkout.src.config import CheckoutSettings
from services.checkout.src.main import create_app

DEMO_SETTINGS = {
    "app_env": "sandbox",
    "demo_mode": True,
    "checkout_service_name": "checkout-demo-fault",
    "checkout_fault_mode": "absent_discount",
    "checkout_log_export_enabled": True,
}


@pytest.mark.parametrize(
    "overrides",
    [
        {"app_env": "production"},
        {"demo_mode": False},
        {"checkout_environment": "production"},
        {"checkout_service_name": "other"},
    ],
)
def test_export_rejects_non_fixture_settings(overrides: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        CheckoutSettings.model_validate({**DEMO_SETTINGS, **overrides})


def test_checkout_exports_a_fixed_record_without_waiting_for_the_collector() -> None:
    started = Event()
    release = Event()
    connection = MagicMock()

    def collector_response() -> MagicMock:
        started.set()
        release.wait(timeout=5)
        return MagicMock(status=200)

    connection.getresponse.side_effect = collector_response
    app = create_app(CheckoutSettings.model_validate(DEMO_SETTINGS))
    with (
        patch(
            "services.checkout.src.log_export.HTTPConnection", return_value=connection
        ) as connect,
        TestClient(app) as client,
    ):
        try:
            response = client.post(
                "/checkout",
                json={"sku": "private-demo-marker", "unit_price_cents": 1000, "quantity": 1},
                headers={"x-request-id": "untrusted-request-id-marker"},
            )
            assert response.status_code == 500
            assert started.wait(timeout=2)
            connect.assert_called_once_with("otel-collector", 4318, timeout=1)
            method, path, body, headers = connection.request.call_args.args
            assert (method, path, headers) == (
                "POST",
                "/v1/logs",
                {"Content-Type": "application/json"},
            )
            assert "private-demo-marker" not in body and "untrusted-request-id-marker" not in body
            record = json.loads(body)["resourceLogs"][0]["scopeLogs"][0]["logRecords"][0]
            assert int(record["timeUnixNano"]) > 0
            assert json.loads(record["body"]["stringValue"]) == {
                "event": "request_failed",
                "route": "/checkout",
                "error": "type_error",
            }
        finally:
            release.set()
