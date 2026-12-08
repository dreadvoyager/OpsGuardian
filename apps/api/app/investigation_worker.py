"""Save the initial evidence snapshot for committed sandbox detections."""

import logging
from collections.abc import Mapping
from socket import gethostname
from time import sleep
from uuid import UUID

from fastapi import HTTPException
from redis import Redis
from redis.exceptions import RedisError, ResponseError
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from apps.api.app.alerts import alert_engine
from apps.api.app.config import get_settings
from apps.api.app.incidents import get_incident
from apps.api.app.investigation import build_investigation
from apps.api.app.relay import STREAM

GROUP = "incident-investigations-v1"
LOGGER = logging.getLogger("opsguardian.investigations")


def persist_detection(engine: Engine, event_id: UUID, *, service: str | None = None) -> bool:
    with engine.connect() as db:
        target = db.execute(
            text("""
                SELECT i.id, s.name FROM outbox o JOIN incidents i ON i.id = o.aggregate_id
                JOIN services s ON s.id = i.service_id
                LEFT JOIN incident_investigations snapshot ON snapshot.incident_id = i.id
                WHERE o.id = :id AND o.event_type = 'incident.detected'
                  AND s.active AND s.environment = 'sandbox' AND snapshot.incident_id IS NULL
                  AND (CAST(:service AS text) IS NULL OR s.name = :service)
            """),
            {"id": event_id, "service": service},
        ).one_or_none()
    if target is None:
        return False
    try:
        incident = get_incident(target.id, target.name)
    except HTTPException as error:
        if error.status_code == 404:
            return False
        raise
    snapshot = build_investigation(incident)
    with engine.begin() as db:
        inserted = db.execute(
            text("""
                INSERT INTO incident_investigations (incident_id, outbox_id, payload)
                VALUES (:incident_id, :event_id, CAST(:payload AS jsonb))
                ON CONFLICT DO NOTHING
                RETURNING incident_id
            """),
            {
                "incident_id": incident.id,
                "event_id": event_id,
                "payload": snapshot.model_dump_json(),
            },
        ).scalar_one_or_none()
        if inserted is None:
            owner = db.execute(
                text("SELECT incident_id FROM incident_investigations WHERE outbox_id = :id"),
                {"id": event_id},
            ).scalar_one_or_none()
            if owner is not None and owner != incident.id:
                raise HTTPException(409, "Investigation event belongs to another incident")
    return inserted is not None


def process_entry(engine: Engine, redis: Redis, stream_id: str, message: Mapping[str, str]) -> None:
    try:
        event_id = UUID(message.get("event_id", ""))
    except ValueError:
        LOGGER.warning("Ignoring investigation stream entry with invalid event ID")
    else:
        # The outbox owns routing and scope. No other payload fields are trusted.
        persist_detection(engine, event_id)
    redis.xack(STREAM, GROUP, stream_id)


def create_group(redis: Redis) -> None:
    try:
        redis.xgroup_create(STREAM, GROUP, id="0-0", mkstream=True)
    except ResponseError as error:
        if not str(error).startswith("BUSYGROUP"):
            raise


def consume(engine: Engine, redis: Redis, consumer: str) -> None:
    cursor = "0-0"
    while True:
        try:
            create_group(redis)
            cursor, recovered, *_ = redis.xautoclaim(
                STREAM,
                GROUP,
                consumer,
                min_idle_time=30_000,
                start_id=cursor,
                count=8,
            )
            batches = redis.xreadgroup(GROUP, consumer, {STREAM: ">"}, count=8, block=1000)
            for _, messages in [(STREAM, recovered), *(batches or [])]:
                for entry_id, fields in messages:
                    process_entry(engine, redis, entry_id, fields)
        except (SQLAlchemyError, RedisError, HTTPException):
            LOGGER.warning("Investigation deferred; unacknowledged entries will be retried")
            sleep(2)


def main() -> None:
    settings = get_settings()
    if settings.app_env != "local" or not settings.demo_mode:
        raise SystemExit("The investigation worker is enabled only in the local demo")
    if not settings.database_url or not settings.redis_url:
        raise SystemExit("The investigation worker needs PostgreSQL and Redis")
    logging.basicConfig(level=logging.INFO)
    with Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=2,
        socket_timeout=3,
        decode_responses=True,
    ) as redis:
        consume(alert_engine(settings.database_url), redis, gethostname())


if __name__ == "__main__":
    main()
