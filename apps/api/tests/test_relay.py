from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from apps.api.app.relay import STREAM, relay_one


@pytest.mark.parametrize("failed", [False, True])
def test_relay_preserves_event_identity_and_updates_after_publish(failed: bool) -> None:
    engine, redis = MagicMock(), MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    result = connection.execute.return_value
    event_id = uuid4()
    result.one_or_none.return_value = SimpleNamespace(
        id=event_id, event_type="incident.detected", payload={"schema_version": 1}
    )
    if failed:
        redis.xadd.side_effect = RedisConnectionError()
    assert relay_one(engine, redis) is True
    redis.xadd.assert_called_once_with(
        STREAM,
        {
            "event_id": str(event_id),
            "event_type": "incident.detected",
            "payload": '{"schema_version": 1}',
        },
    )
    update = str(connection.execute.call_args.args[0])
    assert ("attempts = attempts + 1" if failed else "published_at = CURRENT_TIMESTAMP") in update


def test_empty_outbox_skips_redis() -> None:
    engine, redis = MagicMock(), MagicMock()
    connection = engine.begin.return_value.__enter__.return_value
    connection.execute.return_value.one_or_none.return_value = None
    assert relay_one(engine, redis) is False
    redis.xadd.assert_not_called()
