import json
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from apps.api.app.config import Settings
from apps.api.app.incidents import format_reference, parse_reference, stream_cursor
from apps.api.app.main import create_app

AUTH = ("viewer", "v" * 32)


@pytest.fixture
def viewer(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> TestClient:
    secret = tmp_path / "viewer"
    secret.write_text(AUTH[1], encoding="utf-8")
    monkeypatch.setenv("DASHBOARD_SECRET_FILE", str(secret))
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("APP_ENV", "test")
    with patch("apps.api.app.incidents.get_settings", side_effect=Settings):
        yield TestClient(create_app())


@pytest.mark.parametrize(
    "path",
    [
        "/dashboard/",
        "/api/v1/incidents",
        "/api/v1/events",
        "/api/v1/incidents/INC001/export",
        "/api/v1/verification",
        "/api/v1/incidents/8ad9665d-e4ef-4ec1-9672-d6c855c72c01/investigation",
    ],
)
def test_viewer_routes_require_distinct_credentials(viewer: TestClient, path: str) -> None:
    assert viewer.get(path).status_code == 401
    assert viewer.get(path, headers={"Authorization": "Bearer " + "t" * 32}).status_code == 401
    assert viewer.get(path, auth=("operator", AUTH[1])).status_code == 401
    assert viewer.get(path, auth=("viewer", "incorrect")).status_code == 401


def test_viewer_is_disabled_in_production(
    viewer: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("APP_ENV", "production")
    assert viewer.get("/dashboard/", auth=AUTH).status_code == 404


def test_unavailable_credentials_fail_closed(
    viewer: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DASHBOARD_SECRET_FILE")
    assert viewer.get("/dashboard/", auth=AUTH).status_code == 404
    monkeypatch.setenv("DASHBOARD_SECRET_FILE", "/nonexistent/credentials")
    assert viewer.get("/dashboard/", auth=AUTH).status_code == 503


def test_missing_and_successful_dashboard_build(viewer: TestClient, tmp_path: Path) -> None:
    with patch("apps.api.app.incidents.dashboard_dist", tmp_path):
        assert viewer.get("/dashboard/", auth=AUTH).status_code == 503
        (tmp_path / "index.html").write_text("<h1>Incidents</h1>", encoding="utf-8")
        response = viewer.get("/dashboard/", auth=AUTH)
    assert response.status_code == 200
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]


def test_database_failure_and_unknown_incident(viewer: TestClient) -> None:
    with patch("apps.api.app.incidents.viewer_engine", side_effect=SQLAlchemyError("private")):
        response = viewer.get("/api/v1/incidents", auth=AUTH)
    assert response.status_code == 503 and "private" not in response.text
    with patch("apps.api.app.incidents.read_rows", return_value=[]):
        assert viewer.get(f"/api/v1/incidents/{uuid4()}/timeline", auth=AUTH).status_code == 404


@pytest.mark.parametrize("cursor", ["-1", "\u0661", "9223372036854775808", "1" * 20])
def test_invalid_stream_cursor(cursor: str) -> None:
    with pytest.raises(HTTPException) as error:
        stream_cursor(cursor)
    assert error.value.status_code == 422


def test_pages_scope_rows_and_stream_resumes(viewer: TestClient) -> None:
    incident_id = uuid4()
    now = datetime.now(UTC)
    incident = {
        "id": incident_id,
        "incident_number": 1,
        "service_id": uuid4(),
        "service": "checkout-demo-fault",
        "environment": "sandbox",
        "rule_id": "high_5xx",
        "state": "DETECTED",
        "state_version": 1,
        "severity": "SEV2",
        "opened_at": now,
        "last_seen_at": now,
        "occurrences": 1,
    }
    second = {**incident, "id": uuid4()}
    event = {
        "id": 54,
        "incident_id": incident_id,
        "seq": 2,
        "event_type": "incident.updated",
        "occurred_at": now,
        "summary": "Alert received",
    }
    with patch(
        "apps.api.app.incidents.read_rows",
        side_effect=[
            [incident],
            [incident, second],
            [incident],
            [event, {**event, "seq": 3}],
            [event],
        ],
    ) as query:
        response = viewer.get(f"/api/v1/incidents?cursor={incident_id}&limit=1", auth=AUTH)
        assert response.json()["next_cursor"] == str(incident_id)
        response = viewer.get(f"/api/v1/incidents/{incident_id}/timeline?limit=1", auth=AUTH)
        assert response.json()["next_cursor"] == 2
        with patch("apps.api.app.incidents.monotonic", side_effect=[0, 31]):
            response = viewer.get("/api/v1/events", auth=AUTH, headers={"Last-Event-ID": "53"})
        assert "id: 54\nevent: incident\n" in response.text
        assert query.call_args.kwargs == {"service": "checkout-demo-fault", "cursor": 53}


def test_unconfigured_database_fails_closed(
    viewer: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert viewer.get("/api/v1/incidents", auth=AUTH).status_code == 503


@pytest.mark.parametrize("value", ["INC000", "INC0001", "INC9223372036854775808", "INC5"])
def test_noncanonical_or_overflowing_references_fail(viewer: TestClient, value: str) -> None:
    assert viewer.get(f"/api/v1/incidents/{value}", auth=AUTH).status_code == 422
    assert viewer.get(f"/api/v1/incidents?reference={value}", auth=AUTH).status_code == 422


def test_reference_pattern_keeps_growing_past_three_digits() -> None:
    assert format_reference(1) == "INC001"
    assert parse_reference("INC1000") == 1_000


def test_verification_shows_only_typed_local_results(viewer: TestClient, tmp_path: Path) -> None:
    report = tmp_path / "report.json"
    now = datetime.now(UTC).isoformat()
    payload = {
        "schema_version": 1,
        "run_id": str(uuid4()),
        "status": "running",
        "started_at": now,
        "updated_at": now,
        "completed_at": None,
        "checks": [{"name": "backend", "status": "running"}],
        "collected": 1,
        "passed": 1,
        "failed": 0,
        "skipped": 0,
        "tests": [
            {"id": 1, "group": "alerts", "name": "test_deduplicates_alert", "status": "passed"}
        ],
    }
    with patch(
        "apps.api.app.verification.get_settings",
        return_value=Settings(verification_report_file=report),
    ):
        assert viewer.get("/api/v1/verification", auth=AUTH).json() is None
        report.write_text(json.dumps(payload))
        response = viewer.get("/api/v1/verification", auth=AUTH)
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        assert response.json()["tests"] == payload["tests"]
        for unsafe in (json.dumps({**payload, "stdout": "private runner output"}), "x" * 131_073):
            report.write_text(unsafe)
            response = viewer.get("/api/v1/verification", auth=AUTH)
            assert response.status_code == 503
            assert "private runner output" not in response.text
