"""Bounded, read-only investigation of a service-scoped incident."""

import hashlib
import json
import math
from datetime import datetime, timedelta
from http.client import HTTPConnection
from http.client import HTTPException as HTTPClientError
from typing import Literal
from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter
from pydantic import AwareDatetime, BaseModel, Field

from apps.api.app.config import get_settings
from apps.api.app.incidents import Incident, Viewer, get_incident, read_rows
from apps.api.app.log_evidence import checkout_error_log

router = APIRouter()
MAX_METRIC_RESPONSE_BYTES = 16_384
Missing = Literal["alert_receipt", "prometheus_sample", "correlated_logs", "verified_deployment"]
MetricUnit = Literal["ratio", "seconds", "up"]
ObservationID = Literal["alert", "metric", "log"]


class Observation(BaseModel):
    id: ObservationID
    source: Literal["alertmanager", "prometheus", "loki"]
    reference: str = Field(max_length=100)
    observed_at: AwareDatetime
    summary: str = Field(max_length=200)
    value: float | None = Field(default=None, allow_inf_nan=False)
    unit: MetricUnit | None = None


class EvidenceBundle(BaseModel):
    schema_version: Literal[1] = 1
    incident_id: UUID
    incident_reference: str
    service: str = Field(max_length=100)
    environment: Literal["sandbox"] = "sandbox"
    rule_id: str = Field(max_length=64)
    window_start: AwareDatetime
    window_end: AwareDatetime
    base_sha: None = None
    observations: list[Observation] = Field(max_length=3)
    missing: list[Missing] = Field(max_length=4)


class Diagnosis(BaseModel):
    method: Literal["rule_based"] = "rule_based"
    outcome: Literal["needs_human"] = "needs_human"
    symptom: str
    evidence_ids: list[ObservationID] = Field(max_length=3)
    reason: str
    patch_eligible: Literal[False] = False


class Investigation(BaseModel):
    bundle: EvidenceBundle
    bundle_sha256: str
    diagnosis: Diagnosis
    storage: Literal["on_demand", "saved"] = "on_demand"
    captured_at: AwareDatetime | None = None
    captured_bundle_sha256: str | None = None


SYMPTOMS = {
    "high_5xx": "The checkout error-rate rule fired.",
    "high_latency": "The checkout latency rule fired.",
    "telemetry_unavailable": "Prometheus reported a failed scrape of the checkout fixture.",
}


def metric_query(rule_id: str, service: str) -> tuple[str, str, MetricUnit] | None:
    # Encode the registered label as a quoted PromQL string. No free-form queries.
    selectors = f'service={json.dumps(service)},environment="sandbox"'
    if rule_id == "high_5xx":
        return (
            "checkout-5xx-ratio-v1",
            f'sum(increase(http_server_requests_total{{{selectors},status_class="5xx"}}[15s]))'
            f" / clamp_min(sum(increase(http_server_requests_total{{{selectors}}}[15s])), 1)",
            "ratio",
        )
    if rule_id == "high_latency":
        return (
            "checkout-p95-v1",
            "histogram_quantile(0.95, sum by (le) "
            f"(rate(http_server_request_duration_seconds_bucket{{{selectors},"
            'route="/checkout",method="POST"}[20s])))',
            "seconds",
        )
    if rule_id == "telemetry_unavailable" and service == "checkout-demo-fault":
        return (
            "sandbox-fixture-scrape-v1",
            'up{job="checkout",fixture="fault",instance="checkout-fault:8000"}',
            "up",
        )
    return None


def query_prometheus(query: str, at: datetime) -> float | None:
    # Fixed internal destination, no redirect handling, and a bounded response.
    conn = HTTPConnection("prometheus", 9090, timeout=2)
    try:
        query_path = urlencode({"query": query, "time": at.isoformat()})
        conn.request("GET", f"/api/v1/query?{query_path}")
        response = conn.getresponse()
        if response.status != 200:
            return None
        body = response.read(MAX_METRIC_RESPONSE_BYTES + 1)
        if len(body) > MAX_METRIC_RESPONSE_BYTES:
            return None
        result = json.loads(body)
        data = result["data"]
        if result["status"] != "success" or data["resultType"] != "vector":
            return None
        points = data["result"]
        if not isinstance(points, list) or len(points) != 1:
            return None
        value = float(points[0]["value"][1])
        return value if math.isfinite(value) else None
    except (OSError, HTTPClientError, KeyError, IndexError, TypeError, ValueError, OverflowError):
        return None
    finally:
        conn.close()


def evidence_hash(bundle: EvidenceBundle) -> str:
    encoded = json.dumps(bundle.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def build_investigation(incident: Incident) -> Investigation:
    rows = read_rows(
        """
        SELECT d.id, d.occurred_at
        FROM audit_events a
        JOIN inbound_events d ON d.source = 'alertmanager'
          AND d.external_event_id = a.metadata->>'delivery_key'
        WHERE a.incident_id = :id AND a.service_id = :service_id
          AND a.action = 'incident.detected' AND a.actor_id = 'alertmanager'
        ORDER BY a.timestamp, a.id LIMIT 1
        """,
        id=incident.id,
        service_id=incident.service_id,
    )
    observations: list[Observation] = []
    missing: list[Missing] = []
    symptom = SYMPTOMS.get(incident.rule_id, "A checkout incident was recorded.")
    if rows:
        observations.append(
            Observation(
                id="alert",
                source="alertmanager",
                reference=str(rows[0]["id"]),
                observed_at=rows[0]["occurred_at"],
                summary=symptom,
            )
        )
    else:
        missing.append("alert_receipt")

    # Evaluate at incident creation, rather than using current health as historical evidence.
    end = incident.opened_at
    start = end - timedelta(seconds=20)
    settings = get_settings()
    metric = metric_query(incident.rule_id, incident.service)
    if metric and settings.investigation_prometheus_enabled:
        reference, query, unit = metric
        value = query_prometheus(query, end)
        if value is not None:
            observations.append(
                Observation(
                    id="metric",
                    source="prometheus",
                    reference=reference,
                    observed_at=end,
                    summary="Prometheus query evaluated at incident creation.",
                    value=value,
                    unit=unit,
                )
            )
    if not any(item.id == "metric" for item in observations):
        missing.append("prometheus_sample")

    sample = None
    if (
        settings.investigation_loki_enabled
        and incident.service == "checkout-demo-fault"
        and incident.rule_id == "high_5xx"
    ):
        sample = checkout_error_log(start, end)
    reason = "A verified deployment revision is needed to assess a fix."
    if sample is None:
        missing.append("correlated_logs")
        reason = "Correlated logs and a verified deployment revision are needed to assess a fix."
    else:
        observed_at, summary = sample
        observations.append(
            Observation(
                id="log",
                source="loki",
                reference="sandbox-checkout-errors-v1",
                observed_at=observed_at,
                summary=summary,
            )
        )
    missing.append("verified_deployment")

    bundle = EvidenceBundle(
        incident_id=incident.id,
        incident_reference=incident.reference,
        service=incident.service,
        rule_id=incident.rule_id,
        window_start=start,
        window_end=end,
        observations=observations,
        missing=missing,
    )
    return Investigation(
        bundle=bundle,
        bundle_sha256=evidence_hash(bundle),
        diagnosis=Diagnosis(
            symptom=symptom if rows else "The incident has no verified alert receipt.",
            evidence_ids=[item.id for item in observations],
            reason=reason,
        ),
    )


@router.get("/api/v1/incidents/{incident_id}/investigation")
def get_investigation(incident_id: str, service: Viewer) -> Investigation:
    incident = get_incident(incident_id, service)
    return read_saved_investigation(incident) or build_investigation(incident)


def read_saved_investigation(incident: Incident) -> Investigation | None:
    rows = read_rows(
        "SELECT payload, captured_at FROM incident_investigations WHERE incident_id = :id",
        id=incident.id,
    )
    if not rows:
        return None
    row = rows[0]
    saved = Investigation.model_validate(row["payload"])
    bundle = saved.bundle.model_copy(update={"incident_reference": incident.reference})
    return saved.model_copy(
        update={
            "storage": "saved",
            "captured_at": row["captured_at"],
            "bundle": bundle,
            "bundle_sha256": evidence_hash(bundle),
            "captured_bundle_sha256": saved.bundle_sha256,
        }
    )
