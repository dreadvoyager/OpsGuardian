from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from apps.api.app.config import Settings
from apps.api.app.incidents import Incident
from apps.api.app.investigation import (
    MAX_METRIC_RESPONSE_BYTES,
    build_investigation,
    metric_query,
    query_prometheus,
)

AT = datetime(2026, 12, 3, tzinfo=UTC)


def checkout() -> Incident:
    return Incident(
        id=uuid4(),
        incident_number=1,
        service_id=uuid4(),
        service="checkout-demo-fault",
        environment="sandbox",
        rule_id="high_5xx",
        state="DETECTED",
        state_version=1,
        severity="SEV2",
        opened_at=AT,
        last_seen_at=AT,
        occurrences=1,
    )


def test_investigation_uses_only_scoped_alert_fact_and_fixed_historical_query() -> None:
    incident = checkout()
    receipt = {"id": uuid4(), "occurred_at": AT, "annotation": "Bearer synthetic-secret"}
    with (
        patch("apps.api.app.investigation.read_rows", return_value=[receipt]) as read,
        patch("apps.api.app.investigation.query_prometheus", return_value=0.42) as query,
        patch(
            "apps.api.app.investigation.get_settings",
            return_value=Settings(investigation_prometheus_enabled=True),
        ),
    ):
        result = build_investigation(incident)
        assert result.bundle_sha256 == build_investigation(incident).bundle_sha256
    assert read.call_args.kwargs == {"id": incident.id, "service_id": incident.service_id}
    assert query.call_args.args[1] == AT
    assert 'service="checkout-demo-fault"' in query.call_args.args[0]
    assert result.bundle.observations[1].value == 0.42
    assert result.diagnosis.evidence_ids == ["alert", "metric"]
    assert result.diagnosis.outcome == "needs_human" and not result.diagnosis.patch_eligible
    assert result.bundle.base_sha is None
    assert result.bundle.missing == ["correlated_logs", "verified_deployment"]
    assert "synthetic-secret" not in result.model_dump_json()


def test_missing_evidence_does_not_fabricate_a_sample() -> None:
    with (
        patch("apps.api.app.investigation.read_rows", return_value=[]),
        patch("apps.api.app.investigation.get_settings", return_value=Settings()),
        patch("apps.api.app.investigation.query_prometheus") as query,
    ):
        result = build_investigation(checkout())
    query.assert_not_called()
    assert result.bundle.observations == []
    assert {"alert_receipt", "prometheus_sample"} <= set(result.bundle.missing)
    assert result.diagnosis.evidence_ids == []
    assert not result.diagnosis.patch_eligible


def test_log_evidence_is_scoped_to_checkout_errors_and_keeps_patch_gate_closed() -> None:
    incident = checkout()
    with (
        patch("apps.api.app.investigation.read_rows", return_value=[]),
        patch(
            "apps.api.app.investigation.checkout_error_log", return_value=(AT, "Safe summary")
        ) as logs,
        patch(
            "apps.api.app.investigation.get_settings",
            return_value=Settings(app_env="test", demo_mode=True, investigation_loki_enabled=True),
        ),
    ):
        result = build_investigation(incident)
        logs.assert_called_once_with(AT - timedelta(seconds=20), AT)
        logs.reset_mock()
        for changes in ({"rule_id": "high_latency"}, {"service": "checkout-demo"}):
            assert (
                "correlated_logs"
                in build_investigation(incident.model_copy(update=changes)).bundle.missing
            )
        logs.assert_not_called()
    assert result.bundle.observations[0].source == "loki"
    assert result.diagnosis.evidence_ids == ["log"]
    assert "correlated_logs" not in result.bundle.missing
    assert "verified_deployment" in result.bundle.missing
    assert not result.diagnosis.patch_eligible


def test_query_allows_only_fixed_rules_and_encodes_label_as_a_string() -> None:
    metric = metric_query("high_latency", 'some-service" }')
    assert metric and r'service="some-service\" }"' in metric[1]
    assert metric_query("telemetry_unavailable", "unregistered-service") is None
    assert metric_query("telemetry_unavailable", "checkout-demo-fault")
    assert metric_query("unknown-rule", "checkout-demo-fault") is None


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (
            200,
            b'{"status":"success","data":{"resultType":"vector","result":[{"value":[1,"0.42"]}]}}',
            0.42,
        ),
        (
            200,
            b'{"status":"success","data":{"resultType":"vector","result":[{"value":[1,"NaN"]}]}}',
            None,
        ),
        (200, b'{"status":"success","data":{"resultType":"vector","result":[]}}', None),
        (200, b'{"status":"success","data":{"resultType":"matrix","result":[]}}', None),
        (200, b"x" * (MAX_METRIC_RESPONSE_BYTES + 1), None),
        (200, b"bad JSON", None),
        (302, b"", None),
    ],
)
def test_metric_parser_rejects_unbounded_or_ambiguous_responses(
    status: int, body: bytes, expected: float | None
) -> None:
    connection = MagicMock()
    connection.getresponse.return_value.status = status
    connection.getresponse.return_value.read.return_value = body
    with patch("apps.api.app.investigation.HTTPConnection", return_value=connection) as connector:
        assert query_prometheus("fixture query", AT) == expected
    connector.assert_called_once_with("prometheus", 9090, timeout=2)
    assert connection.request.call_args.args[1].startswith(
        "/api/v1/query?query=fixture+query&time="
    )
    connection.close.assert_called_once()


def test_prometheus_unavailable() -> None:
    with patch("apps.api.app.investigation.HTTPConnection") as connection:
        connection.return_value.request.side_effect = TimeoutError
        assert query_prometheus("fixed query", AT) is None
