"""Publish committed outbox rows to the incident stream with at-least-once delivery."""

import json
import logging
from time import sleep

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from apps.api.app.alerts import alert_engine
from apps.api.app.config import get_settings

STREAM = "opsguardian:incident-events:v1"
LOGGER = logging.getLogger("opsguardian.relay")


def relay_one(engine: Engine, redis: Redis) -> bool:
    with engine.begin() as connection:
        row = connection.execute(
            text("""
                SELECT id, event_type, payload FROM outbox
                WHERE published_at IS NULL AND attempts < 5
                  AND (next_attempt_at IS NULL OR next_attempt_at <= CURRENT_TIMESTAMP)
                ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED
            """)
        ).one_or_none()
        if row is None:
            return False
        try:
            redis.xadd(
                STREAM,
                {
                    "event_id": str(row.id),
                    "event_type": row.event_type,
                    "payload": json.dumps(row.payload),
                },
            )
        except RedisError:
            connection.execute(
                text("""
                    UPDATE outbox SET attempts = attempts + 1,
                        next_attempt_at = CURRENT_TIMESTAMP
                            + make_interval(secs => power(2, attempts + 1))
                    WHERE id = :id
                """),
                {"id": row.id},
            )
            LOGGER.warning("Redis publish failed for outbox event %s", row.id)
        else:
            connection.execute(
                text("""
                    UPDATE outbox SET published_at = CURRENT_TIMESTAMP,
                        next_attempt_at = NULL WHERE id = :id
                """),
                {"id": row.id},
            )
    return True


def main() -> None:
    settings = get_settings()
    if settings.app_env != "local" or not settings.demo_mode:
        raise SystemExit("The incident relay is enabled only in the local demo")
    if not settings.database_url or not settings.redis_url:
        raise SystemExit("The incident relay needs PostgreSQL and Redis")
    logging.basicConfig(level=logging.INFO)
    engine = alert_engine(settings.database_url)
    with Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2) as redis:
        while True:
            try:
                if not relay_one(engine, redis):
                    sleep(1)
            except SQLAlchemyError:
                LOGGER.warning("PostgreSQL relay transaction unavailable")
                sleep(2)


if __name__ == "__main__":
    main()
