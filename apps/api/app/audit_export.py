"""Download the scoped, sanitized incident audit without querying live telemetry."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import AwareDatetime, BaseModel

from apps.api.app.alerts import digest
from apps.api.app.incidents import (
    MAX_CURSOR,
    Cursor,
    Incident,
    TimelinePage,
    Viewer,
    get_incident,
    read_timeline,
)
from apps.api.app.investigation import Investigation, read_saved_investigation

router = APIRouter()


class AuditPage(BaseModel):
    schema_version: Literal[1] = 1
    exported_at: AwareDatetime
    incident: Incident
    through_state_version: int
    timeline: TimelinePage
    saved_investigation: Investigation | None


class AuditExport(BaseModel):
    payload: AuditPage
    payload_sha256: str


@router.get("/api/v1/incidents/{incident_id}/export")
def export_audit(
    incident_id: str,
    service: Viewer,
    response: Response,
    cursor: Cursor = 0,
    through: Annotated[int | None, Query(ge=1, le=MAX_CURSOR)] = None,
) -> AuditExport:
    incident = get_incident(incident_id, service)
    upper = incident.state_version if through is None else through
    if upper > incident.state_version or cursor > upper:
        raise HTTPException(422, "Invalid audit timeline window")
    payload = AuditPage(
        exported_at=datetime.now(UTC),
        incident=incident,
        through_state_version=upper,
        timeline=read_timeline(incident, service, cursor, 100, upper),
        saved_investigation=read_saved_investigation(incident),
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Disposition"] = (
        f'attachment; filename="{incident.reference}-audit.json"'
    )
    return AuditExport(payload=payload, payload_sha256=digest(payload.model_dump(mode="json")))
