"""Recover missing snapshots from durable detections in the local sandbox."""

import argparse
import json
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from apps.api.app.alerts import alert_engine
from apps.api.app.config import get_settings
from apps.api.app.investigation_worker import persist_detection

MAX_BATCH = 20


def missing_detections(engine: Engine, service: str) -> list[UUID]:
    with engine.connect() as connection:
        return list(
            connection.execute(
                text("""
            SELECT o.id FROM outbox o
            JOIN incidents i ON i.id = o.aggregate_id
            JOIN services s ON s.id = i.service_id
            WHERE s.active AND s.environment = 'sandbox' AND s.name = :service
              AND o.event_type = 'incident.detected'
              AND NOT EXISTS (
                  SELECT 1 FROM incident_investigations saved WHERE saved.incident_id = i.id
              )
            ORDER BY o.created_at, o.id LIMIT :batch
        """),
                {"service": service, "batch": MAX_BATCH},
            ).scalars()
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Rebuild the missing snapshots")
    args = parser.parse_args()
    settings = get_settings()
    if settings.app_env != "local" or not settings.demo_mode or not settings.database_url:
        parser.exit(1, "Replay requires the local sandbox and PostgreSQL.\n")
    engine = alert_engine(settings.database_url)
    service = settings.dashboard_service
    rebuilt = 0
    try:
        detections = missing_detections(engine, service)
        if args.apply:
            for detection in detections:
                rebuilt += persist_detection(engine, detection, service=service)
    except (SQLAlchemyError, HTTPException):
        parser.exit(
            1,
            f"Replay stopped after rebuilding {rebuilt} snapshots. "
            "Retry after database recovery.\n",
        )
    print(
        json.dumps(
            {
                "mode": "apply" if args.apply else "preview",
                "candidates": len(detections),
                "rebuilt": rebuilt,
                "batch_limit": MAX_BATCH,
            }
        )
    )


if __name__ == "__main__":
    main()
