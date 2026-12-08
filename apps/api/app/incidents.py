"""Read-only service-scoped dashboard API for the local demo."""

import asyncio
import json
import re
from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path
from secrets import compare_digest
from time import monotonic
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field, computed_field
from sqlalchemy import Engine, RowMapping, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from apps.api.app.alerts import RuleId, alert_engine
from apps.api.app.config import get_settings

router = APIRouter()
dashboard_dist = Path(__file__).resolve().parents[2] / "web" / "dist"
basic_auth = HTTPBasic(auto_error=False, realm="OpsGuardian local demo")
MAX_CURSOR = 2**63 - 1
RecoveryStatus = Literal["proposed", "approved", "deploying", "verifying", "verified", "failed"]


class Incident(BaseModel):
    id: UUID
    incident_number: int = Field(ge=1, exclude=True)
    service_id: UUID
    service: str
    environment: str
    rule_id: str
    state: str
    state_version: int
    severity: str
    opened_at: datetime
    last_seen_at: datetime
    occurrences: int
    closed_at: datetime | None = None
    is_fixture: bool = False
    recovery_status: RecoveryStatus | None = None
    evidence_captured_at: datetime | None = None
    status_updated_at: datetime | None = None

    @computed_field
    @property
    def reference(self) -> str:
        return format_reference(self.incident_number)


class IncidentPage(BaseModel):
    items: list[Incident]
    next_cursor: UUID | None


class TimelineEvent(BaseModel):
    id: int
    incident_id: UUID
    seq: int
    event_type: str
    occurred_at: datetime
    summary: str
    actor_id: str | None = None
    actor_type: str | None = None
    decision: str | None = None
    correlation_id: str | None = None


class TimelinePage(BaseModel):
    items: list[TimelineEvent]
    next_cursor: int | None


def require_viewer(
    credentials: Annotated[HTTPBasicCredentials | None, Depends(basic_auth)],
) -> str:
    settings = get_settings()
    if not settings.demo_mode or settings.app_env not in {"local", "test"}:
        raise HTTPException(404)
    if settings.dashboard_secret_file is None:
        raise HTTPException(404)
    try:
        token = settings.dashboard_secret_file.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        raise HTTPException(503, "Dashboard credentials unavailable") from None
    if len(token) < 32:
        raise HTTPException(503, "Dashboard credentials unavailable")
    if (
        credentials is None
        or not compare_digest(credentials.username.encode(), b"viewer")
        or not compare_digest(credentials.password.encode(), token.encode())
    ):
        raise HTTPException(
            401,
            "Dashboard authentication required",
            {"WWW-Authenticate": 'Basic realm="OpsGuardian local demo"'},
        )
    return settings.dashboard_service


Viewer = Annotated[str, Depends(require_viewer)]
PageLimit = Annotated[int, Query(ge=1, le=100)]
Cursor = Annotated[int, Query(ge=0, le=MAX_CURSOR)]


def viewer_engine() -> Engine:
    url = get_settings().database_url
    if not url:
        raise HTTPException(503, "Incident store unavailable")
    return alert_engine(url)


def read_rows(query: str, **parameters: object) -> list[RowMapping]:
    try:
        with viewer_engine().connect() as connection:
            return list(connection.execute(text(query), parameters).mappings())
    except SQLAlchemyError:
        raise HTTPException(503, "Incident store unavailable") from None


INCIDENT_SELECT = """
    SELECT i.id, i.incident_number, i.service_id, s.name AS service, s.environment,
           i.rule_id, i.state, i.state_version, i.severity, i.opened_at, i.last_seen_at,
           i.occurrences, COALESCE(i.resolved_at, i.archived_at) AS closed_at, i.is_fixture,
           r.status AS recovery_status, evidence.captured_at AS evidence_captured_at,
           latest.occurred_at AS status_updated_at
    FROM incidents i JOIN services s ON s.id = i.service_id
    LEFT JOIN local_recoveries r ON r.incident_id = i.id AND r.service_id = i.service_id
    LEFT JOIN incident_investigations evidence ON evidence.incident_id = i.id
    LEFT JOIN incident_events latest ON latest.incident_id = i.id AND latest.seq = i.state_version
    WHERE s.active AND s.environment = 'sandbox' AND s.name = :service
"""
TIMELINE_SELECT = """
    SELECT e.id, e.incident_id, e.seq, e.event_type, e.occurred_at, e.summary
    FROM incident_events e JOIN incidents i ON i.id = e.incident_id
    JOIN services s ON s.id = i.service_id
    WHERE s.active AND s.environment = 'sandbox' AND s.name = :service
"""
AUDIT_TIMELINE_SELECT = """
    SELECT e.id, e.incident_id, e.seq, e.event_type, e.occurred_at, e.summary,
           audit.actor_id, audit.actor_type, audit.decision, audit.correlation_id
    FROM incident_events e JOIN incidents i ON i.id = e.incident_id
    JOIN services s ON s.id = i.service_id
    LEFT JOIN LATERAL (
        SELECT a.actor_id, a.actor_type, a.decision, a.correlation_id
        FROM audit_events a
        WHERE a.incident_id = i.id AND a.service_id = i.service_id
          AND a.action = e.event_type AND a.timestamp = e.occurred_at
        ORDER BY a.id LIMIT 1
    ) audit ON true
    WHERE s.active AND s.environment = 'sandbox' AND s.name = :service
"""


@router.get("/api/v1/incidents")
def list_incidents(
    service: Viewer,
    state: Annotated[str | None, Query(max_length=32)] = None,
    service_id: UUID | None = None,
    cursor: UUID | None = None,
    limit: PageLimit = 25,
    rule_id: RuleId | None = None,
    reference: Annotated[str | None, Query(max_length=22)] = None,
    lifecycle: Literal["all", "open", "closed"] = "all",
) -> IncidentPage:
    if cursor is not None:
        get_incident(cursor, service)
    rows = read_rows(
        INCIDENT_SELECT  # noqa: S608 - fixed SQL fragments with bound values
        + """
        AND (CAST(:state AS text) IS NULL OR i.state = :state)
        AND (CAST(:service_id AS uuid) IS NULL OR i.service_id = :service_id)
        AND (CAST(:rule_id AS text) IS NULL OR i.rule_id = :rule_id)
        AND (CAST(:number AS bigint) IS NULL OR i.incident_number = :number)
        AND (CAST(:lifecycle AS text) = 'all' OR
             (i.resolved_at IS NULL AND i.archived_at IS NULL) = (:lifecycle = 'open'))
        AND (CAST(:cursor AS uuid) IS NULL OR (i.opened_at, i.id) <
             (SELECT opened_at, id FROM incidents WHERE id = :cursor))
        ORDER BY i.opened_at DESC, i.id DESC LIMIT :limit
        """,
        service=service,
        state=state,
        service_id=service_id,
        cursor=cursor,
        limit=limit + 1,
        rule_id=rule_id,
        lifecycle=lifecycle,
        number=parse_reference(reference) if reference is not None else None,
    )
    items = [Incident.model_validate(row) for row in rows[:limit]]
    return IncidentPage(items=items, next_cursor=items[-1].id if len(rows) > limit else None)


def format_reference(number: int) -> str:
    return f"INC{number:03d}"


def parse_reference(value: str) -> int:
    if re.fullmatch(r"INC[0-9]{3,19}", value) is None:
        raise HTTPException(422, "Invalid incident reference")
    number = int(value[3:])
    if not 0 < number <= MAX_CURSOR or format_reference(number) != value:
        raise HTTPException(422, "Invalid incident reference")
    return number


@router.get("/api/v1/incidents/{incident_id}")
def get_incident(incident_id: str | UUID, service: Viewer) -> Incident:
    value = str(incident_id)
    if value.startswith("INC"):
        rows = read_rows(
            INCIDENT_SELECT + " AND i.incident_number = :number",
            number=parse_reference(value),
            service=service,
        )
    else:
        try:
            parsed_id = UUID(value)
        except ValueError:
            raise HTTPException(422, "Invalid incident ID") from None
        rows = read_rows(INCIDENT_SELECT + " AND i.id = :id", id=parsed_id, service=service)
    if not rows:
        raise HTTPException(404, "Incident not found")
    return Incident.model_validate(rows[0])


@router.get("/api/v1/incidents/{incident_id}/timeline")
def get_timeline(
    incident_id: str, service: Viewer, cursor: Cursor = 0, limit: PageLimit = 50
) -> TimelinePage:
    incident = get_incident(incident_id, service)
    return read_timeline(incident, service, cursor, limit, incident.state_version)


def read_timeline(
    incident: Incident, service: str, cursor: int, limit: int, through: int
) -> TimelinePage:
    rows = read_rows(
        AUDIT_TIMELINE_SELECT
        + """
        AND i.id = :id AND e.seq > :cursor AND e.seq <= :through ORDER BY e.seq LIMIT :limit
        """,
        id=incident.id,
        service=service,
        cursor=cursor,
        limit=limit + 1,
        through=through,
    )
    items = [TimelineEvent.model_validate(row) for row in rows[:limit]]
    return TimelinePage(items=items, next_cursor=items[-1].seq if len(rows) > limit else None)


def stream_cursor(value: str) -> int:
    if not value.isascii() or not value.isdecimal() or len(value) > 19:
        raise HTTPException(422, "Invalid event cursor")
    cursor = int(value)
    if cursor > MAX_CURSOR:
        raise HTTPException(422, "Invalid event cursor")
    return cursor


def read_events(service: str, cursor: int) -> list[TimelineEvent]:
    # Ingress holds the service row lock until commit, so visible IDs for this
    # single service advance in commit order even when other services write.
    rows = read_rows(
        TIMELINE_SELECT + " AND e.id > :cursor ORDER BY e.id LIMIT 100",
        service=service,
        cursor=cursor,
    )
    return [TimelineEvent.model_validate(row) for row in rows]


async def event_stream(
    request: Request, service: str, cursor: int, first: list[TimelineEvent]
) -> AsyncIterator[str]:
    ends = monotonic() + 30
    batch = first
    yield ": connected\n\n"
    while not await request.is_disconnected():
        for event in batch:
            cursor = event.id
            data = json.dumps({"incident_id": str(event.incident_id), "type": event.event_type})
            yield f"id: {cursor}\nevent: incident\ndata: {data}\n\n"
        if monotonic() >= ends:
            return
        if len(batch) < 100:
            await asyncio.sleep(1)
        try:
            batch = await run_in_threadpool(read_events, service, cursor)
        except HTTPException:
            yield "event: unavailable\ndata: {}\n\n"
            return


@router.get("/api/v1/events")
def subscribe(
    request: Request,
    service: Viewer,
    cursor: Cursor = 0,
    last_event_id: Annotated[str | None, Header()] = None,
) -> StreamingResponse:
    if last_event_id is not None:
        cursor = stream_cursor(last_event_id)
    return StreamingResponse(
        event_stream(request, service, cursor, read_events(service, cursor)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.get("/dashboard/", include_in_schema=False)
def dashboard(service: Viewer) -> FileResponse:
    page = dashboard_dist / "index.html"
    if not page.is_file():
        raise HTTPException(503, "Dashboard build unavailable")
    return FileResponse(
        page,
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": (
                "default-src 'self'; frame-ancestors 'none'; object-src 'none'"
            ),
        },
    )
