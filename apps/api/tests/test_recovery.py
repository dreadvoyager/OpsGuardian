import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url

from apps.api.app.alerts import alert_engine
from apps.api.app.config import Settings
from apps.api.app.incidents import Incident
from apps.api.app.main import create_app
from apps.api.app.recovery import Action, RecoveryIntent, record_action
from apps.api.app.recovery_health import deployment_version, verified_healthy

IMAGE = "sha256:" + "a" * 64
OTHER = "sha256:" + "b" * 64
NOW = datetime(2026, 12, 3, tzinfo=UTC)
APPROVER = "a" * 64
CONTROLLER = "b" * 64


def test_role_scope_and_request_limits(tmp_path: Path) -> None:
    approve = tmp_path / "approve"
    controller = tmp_path / "controller"
    approve.write_text(APPROVER)
    controller.write_text(CONTROLLER)
    settings = Settings(
        app_env="test",
        demo_mode=True,
        recovery_approver_secret_file=approve,
        recovery_controller_secret_file=controller,
    )
    client = TestClient(create_app())
    path = "/api/v1/incidents/INC001/recovery"
    payload = {"state_version": 3, "image_id": IMAGE}
    with (
        patch("apps.api.app.recovery.get_settings", return_value=settings),
        patch("apps.api.app.recovery.change_recovery") as act,
    ):
        assert client.post(f"{path}/approve", json=payload).status_code == 403
        assert (
            client.post(
                f"{path}/approve", headers={"Authorization": f"Bearer {CONTROLLER}"}, json=payload
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"{path}/begin", headers={"Authorization": f"Bearer {APPROVER}"}, json=payload
            ).status_code
            == 403
        )
        auth = {"Authorization": f"Bearer {APPROVER}"}
        assert client.post(f"{path}/approve", headers=auth, content=b"x" * 1025).status_code == 413
        assert (
            client.post(
                f"{path}/approve", headers=auth, json={**payload, "image_id": "latest"}
            ).status_code
            == 422
        )
        assert (
            client.post(
                f"{path}/approve", headers=auth, json={**payload, "state_version": "3"}
            ).status_code
            == 422
        )
        controller.write_text(APPROVER)
        assert client.post(f"{path}/approve", headers=auth, json=payload).status_code == 503
        act.assert_not_called()


@pytest.mark.parametrize(("value", "expected"), [(None, False), (0.0, False), (1.0, True)])
def test_health_gate_requires_fresh_target_and_traffic(value: float | None, expected: bool) -> None:
    with patch("apps.api.app.recovery_health.query_prometheus", return_value=value) as query:
        assert verified_healthy(IMAGE, NOW) is expected
    expression, at = query.call_args.args
    assert at == NOW
    for requirement in (
        deployment_version(IMAGE),
        'instance="checkout-fault:8000"',
        "[30s]",
        ">= 30",
        "< 0.01",
        "< 0.8",
        "timestamp",
        "<= 4",
    ):
        assert requirement in expression


@pytest.mark.integration
@pytest.mark.parametrize("healthy", [True, False])
def test_durable_manual_recovery_race_expiry_and_verification(healthy: bool) -> None:
    url = os.getenv("M2_TEST_DATABASE_URL")
    if not url:
        pytest.skip("requires disposable PostgreSQL via M2_TEST_DATABASE_URL")
    parsed = make_url(url)
    assert parsed.host in {"127.0.0.1", "localhost"} and parsed.database == "opsguardian_m2_test"
    with patch("apps.api.app.config.get_settings", return_value=Settings(database_url=url)):
        command.upgrade(Config("alembic.ini"), "head")
    engine = alert_engine(url)
    service = uuid4()
    incident_id = uuid4()
    with engine.begin() as connection:
        connection.execute(
            text("""
            INSERT INTO services (id, name, environment, repo_owner, repo_name, allowed_branch,
                workflow_id, health_target_id) VALUES (:id, :name, 'sandbox', 'local',
                'synthetic', 'main', 'none', 'fixture')
        """),
            {"id": service, "name": f"fixture-{service}"},
        )
        number = connection.execute(
            text("""
            INSERT INTO incidents (id, service_id, fingerprint, rule_id, severity, state,
                state_version, opened_at, last_seen_at, occurrences) VALUES (:id, :service,
                :fingerprint, 'high_5xx', 'SEV2', 'DETECTED', 1, :now, :now, 1)
            RETURNING incident_number
        """),
            {"id": incident_id, "service": service, "fingerprint": service.hex, "now": NOW},
        ).scalar_one()
    incident = Incident(
        id=incident_id,
        incident_number=number,
        service_id=service,
        service="checkout-demo-fault",
        environment="sandbox",
        rule_id="high_5xx",
        state="DETECTED",
        state_version=1,
        severity="SEV2",
        opened_at=NOW,
        last_seen_at=NOW,
        occurrences=1,
    )

    def act(action: Action, version: int, seconds: int = 0, image: str = IMAGE) -> str:
        with engine.begin() as connection:
            return record_action(
                connection,
                incident,
                action,
                RecoveryIntent(state_version=version, image_id=image),
                "sandbox-approver" if action == "approve" else "local-controller",
                NOW + timedelta(seconds=seconds),
            ).status

    assert act("propose", 1) == "proposed"
    with pytest.raises(HTTPException, match="current approval"):
        act("begin", 3)
    with pytest.raises(HTTPException, match="current approval"):
        act("approve", 3, image=OTHER)
    assert act("approve", 3) == "approved"
    with pytest.raises(HTTPException, match="stale or expired"):
        act("begin", 4, 600)

    def consume(_: int) -> str:
        try:
            return act("begin", 4, 5)
        except HTTPException as error:
            assert error.status_code == 409
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as threads:
        assert sorted(threads.map(consume, range(2))) == ["conflict", "deploying"]
    assert act("observe", 5, 10) == "verifying"
    with patch("apps.api.app.recovery.verified_healthy", return_value=False) as gate:
        with pytest.raises(HTTPException, match="healthy window"):
            act("verify", 6, 39)
        gate.assert_not_called()
        with pytest.raises(HTTPException, match="healthy window"):
            act("verify", 6, 41)
        gate.assert_called_once()
    with patch("apps.api.app.recovery.verified_healthy", return_value=healthy):
        assert act("verify", 6, 42 if healthy else 95) == ("verified" if healthy else "failed")
    with engine.connect() as connection:
        params = {"id": incident_id}
        row = connection.execute(
            text("SELECT state, resolved_at FROM incidents WHERE id=:id"), params
        ).one()
        assert row.state == ("RESOLVED" if healthy else "ROLLBACK_REQUIRED")
        assert (row.resolved_at is not None) is healthy
        events = (
            connection.execute(
                text("SELECT event_type FROM incident_events WHERE incident_id=:id ORDER BY seq"),
                params,
            )
            .scalars()
            .all()
        )
        assert events == [
            "recovery.investigate",
            "recovery.propose",
            "recovery.approve",
            "recovery.begin",
            "recovery.observe",
            "recovery.verify" if healthy else "recovery.failed",
        ]
        assert connection.execute(
            text("SELECT count(*) FROM audit_events WHERE incident_id=:id"), params
        ).scalar() == len(events)
        assert connection.execute(
            text("SELECT count(*) FROM outbox WHERE aggregate_id=:id"), params
        ).scalar() == len(events)
