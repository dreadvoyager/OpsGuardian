import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from apps.api.app.alerts import Receipt, alert_engine, digest
from apps.api.app.config import Settings
from apps.api.app.investigation_worker import persist_detection
from apps.api.app.main import create_app
from apps.api.app.replay_investigations import missing_detections

TOKEN = "t" * 32
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
PATH = "/api/v1/webhooks/alertmanager"


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://db/test")
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("ALERT_WEBHOOK_SECRET", TOKEN)
    with patch("apps.api.app.alerts.get_settings", side_effect=Settings):
        yield TestClient(create_app())


def delivery() -> dict:
    return {
        "version": "4",
        "alerts": [
            {
                "status": "firing",
                "startsAt": "2026-12-03T12:00:00Z",
                "labels": {
                    "service": "checkout-demo-fault",
                    "environment": "sandbox",
                    "alertname": "CheckoutHigh5xxDemo",
                    "rule_id": "high_5xx",
                    "severity": "SEV2",
                    "profile": "accelerated-demo",
                    "untrusted": "ignored label",
                },
            }
        ],
    }


def test_valid_alert_is_allowlisted_and_acknowledged(client: TestClient) -> None:
    with patch(
        "apps.api.app.alerts.persist_delivery", return_value=Receipt(accepted=1, duplicates=0)
    ) as persist:
        response = client.post(PATH, json=delivery(), headers=HEADERS)
    assert response.status_code == 202
    assert response.json() == {"accepted": 1, "duplicates": 0}
    assert "untrusted" not in persist.call_args.args[1].alerts[0].labels.model_dump()


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer invalid"}])
def test_authentication_runs_before_parsing(client: TestClient, headers: dict) -> None:
    with patch("apps.api.app.alerts.persist_delivery") as persist:
        response = client.post(PATH, content=b"bad-json", headers=headers)
    assert response.status_code == 401
    persist.assert_not_called()


def test_unconfigured_and_production_ingress_fail_closed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ALERT_WEBHOOK_SECRET")
    assert client.post(PATH, json=delivery(), headers=HEADERS).status_code == 503
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("APP_ENV", "production")
    assert client.post(PATH, json=delivery(), headers=HEADERS).status_code == 404


def test_rejects_oversized_and_unknown_schema(client: TestClient) -> None:
    assert client.post(PATH, content=b"x" * 65_537, headers=HEADERS).status_code == 413
    response = client.post(PATH, json={**delivery(), "version": "99"}, headers=HEADERS)
    assert response.status_code == 422


def test_alert_rule_names_and_severities_cannot_be_mixed(client: TestClient) -> None:
    body = delivery()
    body["alerts"][0]["labels"]["rule_id"] = "telemetry_unavailable"
    with patch("apps.api.app.alerts.persist_delivery") as persist:
        assert client.post(PATH, json=body, headers=HEADERS).status_code == 422
    persist.assert_not_called()


def test_demo_alert_cannot_target_a_non_sandbox_environment(client: TestClient) -> None:
    body = delivery()
    body["alerts"][0]["labels"]["environment"] = "production"
    with patch("apps.api.app.alerts.persist_delivery") as persist:
        assert client.post(PATH, json=body, headers=HEADERS).status_code == 422
    persist.assert_not_called()


def test_file_credentials_take_precedence_and_fail_closed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    secret_path = tmp_path / "alert-token"
    monkeypatch.setenv("ALERT_WEBHOOK_SECRET_FILE", str(secret_path))
    assert client.post(PATH, json=delivery(), headers=HEADERS).status_code == 503
    file_token = "f" * 32
    secret_path.write_text(file_token + "\n", encoding="utf-8")
    assert client.post(PATH, json=delivery(), headers=HEADERS).status_code == 401
    with patch(
        "apps.api.app.alerts.persist_delivery",
        return_value=Receipt(accepted=1, duplicates=0),
    ):
        headers = {"Authorization": f"Bearer {file_token}"}
        assert client.post(PATH, json=delivery(), headers=headers).status_code == 202


def test_persistence_failure_returns_retryable_status(client: TestClient) -> None:
    with patch("apps.api.app.alerts.persist_delivery", side_effect=SQLAlchemyError("private")):
        response = client.post(PATH, json=delivery(), headers=HEADERS)
    assert response.status_code == 503
    assert "private" not in response.text


@pytest.mark.integration
def test_postgres_atomic_ingress_and_concurrent_replays(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    url = os.getenv("M2_TEST_DATABASE_URL")
    if not url:
        pytest.skip("requires disposable PostgreSQL via M2_TEST_DATABASE_URL")
    database = make_url(url)
    assert database.host in {"127.0.0.1", "localhost"}
    assert database.database == "opsguardian_m2_test"
    monkeypatch.setenv("DATABASE_URL", url)
    with patch("apps.api.app.config.get_settings", side_effect=Settings):
        command.upgrade(Config("alembic.ini"), "head")
    engine = alert_engine(url)
    service_id = uuid4()
    service = f"checkout-test-{service_id}"
    with engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO services
                    (id, name, environment, repo_owner, repo_name, allowed_branch,
                     workflow_id, health_target_id)
                VALUES (:id, :name, 'sandbox', 'local', 'synthetic', 'main', 'none', :name)
            """),
            {"id": service_id, "name": service},
        )
    body = delivery()
    body["alerts"][0]["labels"]["service"] = service
    unknown = delivery()["alerts"][0]
    unknown["labels"]["service"] = "zz-unregistered"
    response = client.post(
        PATH, headers=HEADERS, json={"version": "4", "alerts": [*body["alerts"], unknown]}
    )
    assert response.status_code == 422
    with engine.connect() as connection:
        assert (
            connection.execute(
                text("SELECT count(*) FROM incidents WHERE service_id = :id"), {"id": service_id}
            ).scalar_one()
            == 0
        )
        assert (
            connection.execute(
                text(
                    "SELECT count(*) FROM inbound_events "
                    "WHERE sanitized_payload->>'service' = :name"
                ),
                {"name": service},
            ).scalar_one()
            == 0
        )
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(
            pool.map(lambda _: client.post(PATH, headers=HEADERS, json=body), range(4))
        )
    assert all(response.status_code == 202 for response in responses)
    assert sorted(response.json()["accepted"] for response in responses) == [0, 0, 0, 1]
    with engine.connect() as connection:
        original_number = connection.execute(
            text("SELECT incident_number FROM incidents WHERE service_id = :id"),
            {"id": service_id},
        ).scalar_one()

    body["alerts"][0]["startsAt"] = "2026-12-03T12:02:00Z"
    assert client.post(PATH, headers=HEADERS, json=body).json()["accepted"] == 1
    body["alerts"][0].update(status="resolved", endsAt="2026-12-03T12:03:00Z")
    assert client.post(PATH, headers=HEADERS, json=body).json()["accepted"] == 1
    body["alerts"][0]["endsAt"] = "2026-12-03T12:04:00Z"
    assert client.post(PATH, headers=HEADERS, json=body).status_code == 409

    with engine.connect() as connection:
        incident_id, state, version, occurrences, number = connection.execute(
            text(
                "SELECT id, state, state_version, occurrences, incident_number "
                "FROM incidents WHERE service_id=:id"
            ),
            {"id": service_id},
        ).one()
        assert (state, version, occurrences) == ("DETECTED", 2, 2)
        assert number == original_number
        for query in (
            "SELECT count(*) FROM incident_events WHERE incident_id = :id",
            "SELECT count(*) FROM audit_events WHERE incident_id = :id",
            "SELECT count(*) FROM outbox WHERE aggregate_id = :id",
        ):
            assert connection.execute(text(query), {"id": incident_id}).scalar_one() == 2
        first_event_id = connection.execute(
            text("SELECT min(id) FROM incident_events WHERE incident_id = :id"),
            {"id": incident_id},
        ).scalar_one()
        detection, update = (
            connection.execute(
                text("SELECT id FROM outbox WHERE aggregate_id = :id ORDER BY created_at"),
                {"id": incident_id},
            )
            .scalars()
            .all()
        )

    secret = tmp_path / "viewer-token"
    secret.write_text("v" * 32, encoding="utf-8")
    monkeypatch.setenv("DASHBOARD_SECRET_FILE", str(secret))
    monkeypatch.setenv("DASHBOARD_SERVICE", service)
    auth = ("viewer", "v" * 32)
    with patch("apps.api.app.incidents.get_settings", side_effect=Settings):
        response = client.get("/api/v1/incidents?limit=1&state=DETECTED", auth=auth)
        assert response.status_code == 200
        assert [item["id"] for item in response.json()["items"]] == [str(incident_id)]
        reference = response.json()["items"][0]["reference"]
        assert reference == f"INC{original_number:03d}"
        by_ref = client.get(f"/api/v1/incidents?reference={reference}", auth=auth)
        assert by_ref.json()["items"][0]["id"] == str(incident_id)
        assert client.get(f"/api/v1/incidents/{reference}", auth=auth).json()["id"] == str(
            incident_id
        )
        path = f"/api/v1/incidents/{incident_id}/timeline"
        investigation_path = f"/api/v1/incidents/{reference}/investigation"
        assert client.get(path + "?limit=1", auth=auth).json()["next_cursor"] == 1
        assert client.get(path + "?cursor=1", auth=auth).json()["items"][0]["seq"] == 2
        with patch("apps.api.app.incidents.monotonic", side_effect=[0, 31]):
            response = client.get(
                "/api/v1/events", auth=auth, headers={"Last-Event-ID": str(first_event_id)}
            )
        assert response.status_code == 200
        assert "incident.updated" in response.text and "incident.detected" not in response.text
        evidence_response = client.get(investigation_path, auth=auth)
        assert evidence_response.status_code == 200
        investigation = evidence_response.json()
        assert investigation["storage"] == "on_demand"
        assert investigation["bundle"]["observations"][0]["source"] == "alertmanager"
        assert investigation["diagnosis"]["patch_eligible"] is False
        assert missing_detections(engine, service) == [detection]
        assert missing_detections(engine, "other-unregistered-service") == []
        assert not persist_detection(engine, update, service=service)
        assert not persist_detection(engine, detection, service="other-unregistered-service")

        def rebuild(_: int) -> bool:
            return persist_detection(engine, detection, service=service)

        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(rebuild, range(2))) == [False, True]
        saved = client.get(investigation_path, auth=auth).json()
        assert not persist_detection(engine, detection, service=service)
        assert missing_detections(engine, service) == []
        assert saved["storage"] == "saved"
        assert saved["bundle"]["incident_reference"] == reference
        assert saved == client.get(investigation_path, auth=auth).json()
        progress = client.get(f"/api/v1/incidents/{reference}", auth=auth).json()
        assert progress["evidence_captured_at"] == saved["captured_at"]
        assert progress["status_updated_at"] is not None
        assert progress["recovery_status"] is None
        exported = client.get(f"/api/v1/incidents/{reference}/export?through=1", auth=auth)
        assert exported.status_code == 200
        assert (
            exported.headers["content-disposition"]
            == f'attachment; filename="{reference}-audit.json"'
        )
        assert exported.headers["cache-control"] == "no-store"
        body_export = exported.json()
        payload = body_export["payload"]
        assert body_export["payload_sha256"] == digest(payload)
        assert [item["seq"] for item in payload["timeline"]["items"]] == [1]
        assert payload["timeline"]["items"][0]["actor_id"] == "alertmanager"
        assert payload["saved_investigation"] == saved
        assert (
            client.get(f"/api/v1/incidents/{reference}/export?through=3", auth=auth).status_code
            == 422
        )
        monkeypatch.setenv("DASHBOARD_SERVICE", "other-unregistered-service")
        assert client.get(path, auth=auth).status_code == 404
        assert client.get(investigation_path, auth=auth).status_code == 404
        assert client.get(f"/api/v1/incidents/{reference}/export", auth=auth).status_code == 404
        assert client.get("/api/v1/incidents", auth=auth).json()["items"] == []
        with patch("apps.api.app.incidents.monotonic", side_effect=[0, 31]):
            response = client.get("/api/v1/events", auth=auth)
        assert "event: incident" not in response.text

        monkeypatch.setenv("DASHBOARD_SERVICE", service)
        for rule_id, alertname, severity in (
            ("high_latency", "CheckoutHighLatencyDemo", "SEV2"),
            ("telemetry_unavailable", "CheckoutTelemetryUnavailableDemo", "SEV3"),
        ):
            alert = delivery()
            alert["alerts"][0]["labels"].update(
                service=service, rule_id=rule_id, alertname=alertname, severity=severity
            )
            assert client.post(PATH, headers=HEADERS, json=alert).json()["accepted"] == 1
            assert client.post(PATH, headers=HEADERS, json=alert).json()["duplicates"] == 1
            rows = client.get(f"/api/v1/incidents?rule_id={rule_id}", auth=auth).json()["items"]
            assert [(row["rule_id"], row["severity"]) for row in rows] == [(rule_id, severity)]
        references = {
            item["reference"] for item in client.get("/api/v1/incidents", auth=auth).json()["items"]
        }
        assert len(references) == 3 and reference in references
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE incidents SET state='ARCHIVED', archived_at=now() WHERE id=:id"),
                {"id": incident_id},
            )
        closed = client.get("/api/v1/incidents?lifecycle=closed", auth=auth).json()["items"]
        assert [(item["reference"], item["state"]) for item in closed] == [(reference, "ARCHIVED")]
        assert closed[0]["closed_at"] is not None
        assert client.get("/api/v1/incidents?lifecycle=open", auth=auth).json()["items"] == [
            item
            for item in client.get("/api/v1/incidents", auth=auth).json()["items"]
            if item["closed_at"] is None
        ]
        first_event = client.get(path, auth=auth).json()["items"][0]
        assert (
            first_event["actor_id"],
            first_event["decision"],
            first_event["correlation_id"],
        ) == (
            "alertmanager",
            "accepted",
            str(incident_id),
        )
        body["alerts"][0].update(status="firing", startsAt="2026-12-03T12:05:00Z")
        assert client.post(PATH, headers=HEADERS, json=body).json()["accepted"] == 1
        open_errors = client.get(
            "/api/v1/incidents?lifecycle=open&rule_id=high_5xx", auth=auth
        ).json()["items"]
        assert [item["state"] for item in open_errors] == ["DETECTED"]
        assert open_errors[0]["reference"] != reference
