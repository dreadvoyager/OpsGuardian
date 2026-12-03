"""Authenticated ingress for the accelerated checkout alert."""

import hashlib
import json
from datetime import UTC, datetime
from functools import lru_cache
from secrets import compare_digest
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, Field, ValidationError, model_validator
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from apps.api.app.config import get_settings

router = APIRouter()
MAX_BODY = 65_536
RuleId = Literal["high_5xx", "high_latency", "telemetry_unavailable"]
RULES = {
    "high_5xx": ("CheckoutHigh5xxDemo", "SEV2", "Checkout high 5xx alert received"),
    "high_latency": ("CheckoutHighLatencyDemo", "SEV2", "Checkout latency alert received"),
    "telemetry_unavailable": (
        "CheckoutTelemetryUnavailableDemo",
        "SEV3",
        "Checkout telemetry unavailable",
    ),
}


class AlertLabels(BaseModel):
    service: str = Field(min_length=1, max_length=100)
    environment: Literal["sandbox"]
    alertname: str = Field(max_length=64)
    rule_id: RuleId
    severity: Literal["SEV2", "SEV3"]
    profile: Literal["accelerated-demo"]

    @model_validator(mode="after")
    def validate_rule_labels(self) -> "AlertLabels":
        alert_name, severity, _ = RULES[self.rule_id]
        if (self.alertname, self.severity) != (alert_name, severity):
            raise ValueError("alert name or severity does not match registered rule")
        return self


class Alert(BaseModel):
    status: Literal["firing", "resolved"]
    labels: AlertLabels
    startsAt: AwareDatetime
    endsAt: AwareDatetime | None = None


class Delivery(BaseModel):
    version: Literal["4"]
    alerts: list[Alert] = Field(min_length=1, max_length=32)
    truncatedAlerts: Literal[0] = 0


class Receipt(BaseModel):
    accepted: int
    duplicates: int


def digest(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


@lru_cache(maxsize=1)
def alert_engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 3})


def record_alert(connection: Connection, alert: Alert) -> bool:
    labels = alert.labels
    service_id = connection.execute(
        text("""
            SELECT id FROM services
            WHERE name = :name AND environment = :environment AND active
            FOR UPDATE
        """),
        {"name": labels.service, "environment": labels.environment},
    ).scalar_one_or_none()
    if service_id is None:
        raise HTTPException(422, "Unregistered alert target")

    now = datetime.now(UTC)
    starts_at = alert.startsAt.astimezone(UTC)
    occurred_at = starts_at
    if alert.status == "resolved":
        if alert.endsAt is None or alert.endsAt < starts_at:
            raise HTTPException(422, "Invalid resolution time")
        occurred_at = alert.endsAt.astimezone(UTC)
    fingerprint = digest([str(service_id), labels.environment, labels.rule_id, ""])
    external_id = digest([fingerprint, alert.status, starts_at.isoformat()])
    payload = {
        **labels.model_dump(),
        "status": alert.status,
        "starts_at": starts_at.isoformat(),
        "occurred_at": occurred_at.isoformat(),
    }
    payload_hash = digest(payload)
    inserted_id = connection.execute(
        text("""
            INSERT INTO inbound_events
                (id, source, external_event_id, schema_version, occurred_at, received_at,
                 sanitized_payload, payload_hash, status)
            VALUES (:id, 'alertmanager', :key, 1, :occurred_at, :now,
                    CAST(:payload AS jsonb), :hash, 'processed')
            ON CONFLICT (source, external_event_id) DO NOTHING RETURNING id
        """),
        {
            "id": uuid4(),
            "key": external_id,
            "occurred_at": occurred_at,
            "now": now,
            "payload": json.dumps(payload),
            "hash": payload_hash,
        },
    ).scalar_one_or_none()
    if inserted_id is None:
        previous_hash = connection.execute(
            text("""
                SELECT payload_hash FROM inbound_events
                WHERE source = 'alertmanager' AND external_event_id = :key
            """),
            {"key": external_id},
        ).scalar_one()
        if previous_hash != payload_hash:
            raise HTTPException(409, "Conflicting alert delivery")
        return False

    # Monitoring resolution is evidence only. Recovery owns the incident state.
    if alert.status == "firing":
        record_firing(connection, service_id, fingerprint, starts_at, now, external_id, labels)
    return True


def record_firing(
    connection: Connection,
    service_id: object,
    fingerprint: str,
    starts_at: datetime,
    now: datetime,
    external_id: str,
    labels: AlertLabels,
) -> None:
    incident_id, version = connection.execute(
        text("""
            INSERT INTO incidents
                (id, service_id, fingerprint, rule_id, severity, state, state_version,
                 opened_at, last_seen_at, occurrences)
            VALUES (:id, :service_id, :fingerprint, :rule_id, :severity, 'DETECTED', 1,
                    :now, :starts_at, 1)
            ON CONFLICT (fingerprint) WHERE resolved_at IS NULL AND archived_at IS NULL
            DO UPDATE SET
                occurrences = incidents.occurrences + 1,
                state_version = incidents.state_version + 1,
                last_seen_at = greatest(incidents.last_seen_at, excluded.last_seen_at)
            RETURNING id, state_version
        """),
        {
            "id": uuid4(),
            "service_id": service_id,
            "fingerprint": fingerprint,
            "now": now,
            "starts_at": starts_at,
            "rule_id": labels.rule_id,
            "severity": labels.severity,
        },
    ).one()
    event_type = "incident.detected" if version == 1 else "incident.updated"
    values = {
        "incident_id": incident_id,
        "service_id": service_id,
        "event_type": event_type,
        "version": version,
        "now": now,
        "external_id": external_id,
        "incident_key": str(incident_id),
        "summary": RULES[labels.rule_id][2],
    }
    connection.execute(
        text("""
            INSERT INTO incident_events (incident_id, seq, event_type, occurred_at, summary)
            VALUES (:incident_id, :version, :event_type, :now, :summary)
        """),
        values,
    )
    connection.execute(
        text("""
            INSERT INTO audit_events
                (id, actor_type, actor_id, service_id, incident_id, action, target_id,
                 decision, correlation_id, timestamp, metadata)
            VALUES (:id, 'service', 'alertmanager', :service_id, :incident_id, :event_type,
                    :incident_key, 'accepted', :incident_key, :now,
                    jsonb_build_object('delivery_key', CAST(:external_id AS text)))
        """),
        {**values, "id": uuid4()},
    )
    connection.execute(
        text("""
            INSERT INTO outbox (id, event_type, aggregate_id, payload, created_at)
            VALUES (:id, :event_type, :incident_id, CAST(:payload AS jsonb), :now)
        """),
        {
            **values,
            "id": uuid4(),
            "payload": json.dumps(
                {
                    "schema_version": 1,
                    "event_type": event_type,
                    "incident_id": str(incident_id),
                    "service_id": str(service_id),
                    "state_version": version,
                    "occurred_at": now.isoformat(),
                    "causation_id": external_id,
                    "rule_id": labels.rule_id,
                    "severity": labels.severity,
                }
            ),
        },
    )


@router.post("/api/v1/webhooks/alertmanager", status_code=202)
async def ingest_alert(request: Request) -> Receipt:
    from starlette.concurrency import run_in_threadpool

    settings = get_settings()
    token = settings.alert_webhook_secret.get_secret_value()
    if not settings.demo_mode or settings.app_env not in {"local", "test", "sandbox"}:
        raise HTTPException(404)
    if settings.alert_webhook_secret_file is not None:
        try:
            token = settings.alert_webhook_secret_file.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            raise HTTPException(503, "Alert credentials unavailable") from None
    if len(token) < 32 or not settings.database_url:
        raise HTTPException(503, "Alert ingress unavailable")
    supplied = request.headers.get("Authorization", "").encode()
    if not compare_digest(supplied, f"Bearer {token}".encode()):
        raise HTTPException(401, "Invalid alert credentials", {"WWW-Authenticate": "Bearer"})
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY:
            raise HTTPException(413, "Alert delivery exceeds size limit")
        body.extend(chunk)
    try:
        delivery = Delivery.model_validate_json(body)
    except ValidationError:
        raise HTTPException(422, "Invalid alert delivery") from None
    try:
        return await run_in_threadpool(persist_delivery, settings.database_url, delivery)
    except SQLAlchemyError:
        raise HTTPException(503, "Alert persistence unavailable") from None


def persist_delivery(database_url: str, delivery: Delivery) -> Receipt:
    with alert_engine(database_url).begin() as connection:
        # Deterministic lock order for deliveries covering multiple services.
        alerts = sorted(
            delivery.alerts, key=lambda item: (item.labels.service, item.labels.environment)
        )
        accepted = sum(record_alert(connection, alert) for alert in alerts)
    return Receipt(accepted=accepted, duplicates=len(alerts) - accepted)
