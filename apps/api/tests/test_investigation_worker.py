from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from redis.exceptions import ResponseError
from sqlalchemy.exc import SQLAlchemyError

from apps.api.app.investigation_worker import GROUP, create_group, process_entry
from apps.api.app.relay import STREAM


def test_stream_entry_is_acknowledged_after_database_work() -> None:
    engine, redis = MagicMock(), MagicMock()
    event_id = uuid4()

    def persist(db: object, id_: object) -> None:
        assert (db, id_) == (engine, event_id)
        redis.xack.assert_not_called()

    with patch("apps.api.app.investigation_worker.persist_detection", side_effect=persist):
        process_entry(engine, redis, "1-0", {"event_id": str(event_id), "service": "untrusted"})
    redis.xack.assert_called_once_with(STREAM, GROUP, "1-0")


def test_database_failure_leaves_stream_entry_pending() -> None:
    engine, redis = MagicMock(), MagicMock()
    with (
        patch("apps.api.app.investigation_worker.persist_detection", side_effect=SQLAlchemyError),
        pytest.raises(SQLAlchemyError),
    ):
        process_entry(engine, redis, "1-0", {"event_id": str(uuid4())})
    redis.xack.assert_not_called()


def test_invalid_event_id_does_not_reach_database() -> None:
    engine, redis = MagicMock(), MagicMock()
    with patch("apps.api.app.investigation_worker.persist_detection") as persist:
        process_entry(engine, redis, "1-0", {"event_id": "malformed"})
    persist.assert_not_called()
    redis.xack.assert_called_once_with(STREAM, GROUP, "1-0")


def test_existing_consumer_group_is_reused() -> None:
    redis = MagicMock()
    redis.xgroup_create.side_effect = ResponseError("BUSYGROUP Consumer Group name already exists")
    create_group(redis)
    redis.xgroup_create.assert_called_once_with(STREAM, GROUP, id="0-0", mkstream=True)
    redis.xgroup_create.side_effect = ResponseError("unknown error")
    with pytest.raises(ResponseError):
        create_group(redis)
