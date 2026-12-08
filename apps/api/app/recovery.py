"""Approval and verification ledger for the trusted local recovery controller."""

import json
from datetime import UTC, datetime, timedelta
from secrets import compare_digest
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import Connection, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from apps.api.app.config import get_settings
from apps.api.app.incidents import (
    Incident,
    RecoveryStatus,
    Viewer,
    get_incident,
    read_rows,
    viewer_engine,
)
from apps.api.app.recovery_health import DEADLINE_SECONDS, WINDOW_SECONDS, verified_healthy

router = APIRouter()
SERVICE = "checkout-demo-fault"
Action = Literal["propose", "approve", "begin", "observe", "verify"]
APPROVAL_SECONDS = 600


class RecoveryIntent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    state_version: int = Field(gt=0, le=2**31 - 1)
    image_id: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")


class Recovery(BaseModel):
    image_id: str
    status: RecoveryStatus
    expires_at: AwareDatetime | None
    started_at: AwareDatetime | None
    observed_at: AwareDatetime | None
    completed_at: AwareDatetime | None


class RecoveryView(BaseModel):
    enabled: bool
    recovery: Recovery | None
    approved_at: AwareDatetime | None = None


def recovery_enabled() -> bool:
    settings = get_settings()
    return (
        settings.demo_mode
        and settings.app_env in {"local", "test"}
        and settings.dashboard_service == SERVICE
        and settings.recovery_approver_secret_file is not None
        and settings.recovery_controller_secret_file is not None
    )


def recovery_actor(request: Request, action: Action) -> str:
    if not recovery_enabled():
        raise HTTPException(404)
    settings = get_settings()
    paths = settings.recovery_approver_secret_file, settings.recovery_controller_secret_file
    try:
        approver, controller = (path.read_text(encoding="utf-8").strip() for path in paths if path)
        if min(len(approver), len(controller)) < 32 or compare_digest(approver, controller):
            raise ValueError
    except (OSError, ValueError, TypeError):
        raise HTTPException(503, "Separate recovery credentials are required") from None
    actor, token = (
        ("sandbox-approver", approver) if action == "approve" else ("local-controller", controller)
    )
    supplied = request.headers.get("Authorization", "")
    if not compare_digest(supplied.encode(), f"Bearer {token}".encode()):
        raise HTTPException(403, "This recovery action requires a different role")
    return actor


@router.get("/api/v1/incidents/{incident_id}/recovery")
def get_recovery(incident_id: str, service: Viewer) -> RecoveryView:
    incident = get_incident(incident_id, service)
    enabled = recovery_enabled() and incident.rule_id == "high_5xx"
    rows = (
        read_rows(
            """
            SELECT r.*, (
                SELECT max(a.timestamp) FROM audit_events a
                WHERE a.incident_id = r.incident_id AND a.service_id = r.service_id
                  AND a.action = 'recovery.approve' AND a.decision = 'accepted'
            ) AS approved_at
            FROM local_recoveries r WHERE r.incident_id = :id AND r.service_id = :service_id
            """,
            id=incident.id,
            service_id=incident.service_id,
        )
        if enabled
        else []
    )
    return RecoveryView(
        enabled=enabled,
        recovery=Recovery.model_validate(rows[0]) if rows else None,
        approved_at=rows[0]["approved_at"] if rows else None,
    )


EVENTS = {
    "investigate": "Manual checkout recovery investigation started",
    "propose": "Known-good sandbox image proposed for manual recovery",
    "approve": "Sandbox approver authorized the exact recovery image",
    "begin": "Release approval consumed by the local controller",
    "observe": "Controller confirmed the approved image is running",
    "verify": "Recovery verified against the approved image and fresh checkout telemetry",
    "failed": "Recovery verification timed out. The incident remains open",
}


def transition(
    connection: Connection,
    incident: Incident,
    state: str,
    event: str,
    actor: str,
    image_id: str,
    now: datetime,
) -> int:
    version = incident.state_version + 1
    values = {
        "incident_id": incident.id,
        "service_id": incident.service_id,
        "state": state,
        "version": version,
        "expected": incident.state_version,
        "now": now,
        "resolved_at": now if state == "RESOLVED" else None,
        "event": f"recovery.{event}",
        "summary": EVENTS[event],
        "actor": actor,
        "actor_type": "user" if actor == "sandbox-approver" else "service",
        "target": image_id,
        "correlation": str(incident.id),
    }
    updated = connection.execute(
        text("""
        UPDATE incidents SET state = :state, state_version = :version, resolved_at = :resolved_at
        WHERE id = :incident_id AND state_version = :expected RETURNING state_version
    """),
        values,
    ).scalar_one_or_none()
    if updated is None:
        raise HTTPException(409, "Incident changed. Reload before continuing")
    connection.execute(
        text("""
        INSERT INTO incident_events (incident_id, seq, event_type, occurred_at, summary)
        VALUES (:incident_id, :version, :event, :now, :summary)
    """),
        values,
    )
    connection.execute(
        text("""
        INSERT INTO audit_events (id, actor_type, actor_id, service_id, incident_id, action,
            target_id, decision, correlation_id, timestamp, metadata)
        VALUES (:id, :actor_type, :actor, :service_id, :incident_id, :event, :target,
            'accepted', :correlation, :now,
            jsonb_build_object('state_version', CAST(:version AS integer)))
    """),
        {**values, "id": uuid4()},
    )
    payload = json.dumps(
        {
            "schema_version": 1,
            "event_type": values["event"],
            "incident_id": str(incident.id),
            "service_id": str(incident.service_id),
            "state_version": version,
            "occurred_at": now.isoformat(),
        }
    )
    connection.execute(
        text("""
        INSERT INTO outbox (id, event_type, aggregate_id, payload, created_at)
        VALUES (:id, :event, :incident_id, CAST(:payload AS jsonb), :now)
    """),
        {**values, "id": uuid4(), "payload": payload},
    )
    return version


def record_action(
    connection: Connection,
    incident: Incident,
    action: Action,
    intent: RecoveryIntent,
    actor: str,
    now: datetime,
) -> Recovery:
    # Alert ingress uses the same service lock, keeping timeline IDs ordered on commit.
    connection.execute(
        text("SELECT id FROM services WHERE id = :id AND active FOR UPDATE"),
        {"id": incident.service_id},
    ).scalar_one()
    current = connection.execute(
        text("""
        SELECT state, state_version FROM incidents WHERE id = :id FOR UPDATE
    """),
        {"id": incident.id},
    ).one()
    if current.state_version != intent.state_version:
        raise HTTPException(409, "Incident changed. Reload before continuing")
    incident = incident.model_copy(
        update={"state": current.state, "state_version": current.state_version}
    )
    params = {
        "id": incident.id,
        "service_id": incident.service_id,
        "image_id": intent.image_id,
        "now": now,
    }
    row = (
        connection.execute(text("SELECT * FROM local_recoveries WHERE incident_id = :id"), params)
        .mappings()
        .one_or_none()
    )

    if action == "propose":
        if row or incident.state not in {"DETECTED", "NEEDS_HUMAN"}:
            raise HTTPException(409, "This incident already has a recovery decision")
        if incident.state == "DETECTED":
            version = transition(
                connection, incident, "INVESTIGATING", "investigate", actor, intent.image_id, now
            )
            incident = incident.model_copy(update={"state_version": version})
        transition(connection, incident, "NEEDS_HUMAN", action, actor, intent.image_id, now)
        created = (
            connection.execute(
                text("""
            INSERT INTO local_recoveries (incident_id, service_id, image_id, status)
            VALUES (:id, :service_id, :image_id, 'proposed') RETURNING *
        """),
                params,
            )
            .mappings()
            .one()
        )
        return Recovery.model_validate(created)

    required = {
        "approve": "proposed",
        "begin": "approved",
        "observe": "deploying",
        "verify": "verifying",
    }
    if not row or row["status"] != required[action] or row["image_id"] != intent.image_id:
        raise HTTPException(409, "Recovery action does not match the current approval and image")
    extra: dict[str, object] = {}
    state = "NEEDS_HUMAN"
    event: str = action
    if action == "approve":
        status = "approved"
        extra = {
            "expires": now + timedelta(seconds=APPROVAL_SECONDS),
            "approved": incident.state_version + 1,
        }
    elif action == "begin":
        if row["approved_version"] != current.state_version or now >= row["expires_at"]:
            raise HTTPException(409, "The release approval is stale or expired")
        if (
            connection.execute(
                text("""
            SELECT 1 FROM local_recoveries
            WHERE service_id = :service_id AND status IN ('deploying', 'verifying')
        """),
                params,
            ).scalar_one_or_none()
            is not None
        ):
            raise HTTPException(409, "A recovery is already in progress for this service")
        status = "deploying"
        extra = {"started": now}
    elif action == "observe":
        status, state = "verifying", "VERIFYING"
        extra = {"observed": now}
    else:
        if now >= row["started_at"] + timedelta(seconds=DEADLINE_SECONDS):
            status, state, event = "failed", "ROLLBACK_REQUIRED", "failed"
        elif now < row["observed_at"] + timedelta(seconds=WINDOW_SECONDS) or not verified_healthy(
            intent.image_id, now
        ):
            raise HTTPException(
                409, "Waiting for a full healthy window with fresh checkout traffic"
            )
        else:
            status, state = "verified", "RESOLVED"
        extra = {"completed": now}
    transition(connection, incident, state, event, actor, intent.image_id, now)
    changed = (
        connection.execute(
            text("""
        UPDATE local_recoveries SET status = :status,
          approved_version = coalesce(:approved, approved_version),
          expires_at = coalesce(:expires, expires_at), started_at = coalesce(:started, started_at),
          observed_at = coalesce(:observed, observed_at),
          completed_at = coalesce(:completed, completed_at)
        WHERE incident_id = :id RETURNING *
    """),
            {
                **params,
                **dict.fromkeys(("approved", "expires", "started", "observed", "completed")),
                **extra,
                "status": status,
            },
        )
        .mappings()
        .one()
    )
    return Recovery.model_validate(changed)


def change_recovery(
    incident_id: str, action: Action, intent: RecoveryIntent, actor: str
) -> Recovery:
    incident = get_incident(incident_id, SERVICE)
    if incident.rule_id != "high_5xx":
        raise HTTPException(409, "The recovery fixture is available for checkout errors")
    try:
        with viewer_engine().begin() as connection:
            return record_action(connection, incident, action, intent, actor, datetime.now(UTC))
    except SQLAlchemyError:
        raise HTTPException(503, "Recovery ledger unavailable") from None


@router.post("/api/v1/incidents/{incident_id}/recovery/{action}")
async def act_on_recovery(incident_id: str, action: Action, request: Request) -> Recovery:
    actor = recovery_actor(request, action)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 1024:
            raise HTTPException(413, "Recovery request exceeds size limit")
        body.extend(chunk)
    try:
        intent = RecoveryIntent.model_validate_json(body)
    except ValidationError:
        raise HTTPException(422, "A state version and exact image ID are required") from None
    return await run_in_threadpool(change_recovery, incident_id, action, intent, actor)
