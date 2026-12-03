import json
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import pytest

from apps.api.app.log_evidence import MAX_RESPONSE_BYTES, checkout_error_log, unix_ns

END = datetime(2026, 12, 3, tzinfo=UTC)
START = END - timedelta(seconds=20)
MATCH = END - timedelta(seconds=1)
LABELS = {"service_name": "checkout-demo-fault", "deployment_environment_name": "sandbox"}
ERROR = {"event": "request_failed", "route": "/checkout", "error": "type_error"}


def stream(labels: dict[str, str], at: datetime, record: dict[str, str]) -> dict[str, object]:
    return {"stream": labels, "values": [[str(unix_ns(at)), json.dumps(record)]]}


def response(*streams: dict[str, object]) -> bytes:
    return json.dumps(
        {"status": "success", "data": {"resultType": "streams", "result": streams}}
    ).encode()


def test_query_validates_scope_and_time_and_returns_only_a_fixed_summary() -> None:
    connection = MagicMock()
    connection.getresponse.return_value.status = 200
    connection.getresponse.return_value.read.return_value = response(
        stream(LABELS, MATCH, ERROR),
        stream(LABELS, END, ERROR),
        stream(LABELS, START - timedelta(seconds=1), ERROR),
        stream({**LABELS, "service_name": "checkout-demo"}, END - timedelta(microseconds=1), ERROR),
        stream({**LABELS, "deployment_environment_name": "production"}, MATCH, ERROR),
        stream(LABELS, MATCH, {**ERROR, "request_id": "untrusted value"}),
    )
    with patch("apps.api.app.log_evidence.HTTPConnection", return_value=connection) as connect:
        assert checkout_error_log(START, END) == (
            MATCH,
            "Checkout logged a TypeError during the incident window.",
        )
    connect.assert_called_once_with("loki", 3100, timeout=2)
    method, target = connection.request.call_args.args
    query = parse_qs(urlsplit(target).query)
    assert method == "GET" and urlsplit(target).path == "/loki/api/v1/query_range"
    assert query == {
        "query": ['{service_name="checkout-demo-fault",deployment_environment_name="sandbox"}'],
        "start": [str(unix_ns(START))],
        "end": [str(unix_ns(END))],
        "limit": ["10"],
        "direction": ["backward"],
    }
    connection.getresponse.return_value.read.assert_called_once_with(MAX_RESPONSE_BYTES + 1)
    connection.close.assert_called_once()


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (302, b""),
        (200, b"x" * (MAX_RESPONSE_BYTES + 1)),
        (200, b"invalid JSON"),
        (200, response(stream(LABELS, MATCH, {**ERROR, "error": "synthetic arbitrary text"}))),
        (200, response(stream(LABELS, MATCH, {**ERROR, "route": "/customer"}))),
        (200, response(stream(LABELS, MATCH, {**ERROR, "request_id": "sensitive"}))),
        (200, response(*[stream(LABELS, MATCH, ERROR)] * 11)),
        (200, response(stream({**LABELS, "service_name": "other"}, MATCH, ERROR))),
        (
            200,
            response(stream({**LABELS, "deployment_environment_name": "production"}, MATCH, ERROR)),
        ),
        (
            200,
            response(
                stream(LABELS, END, ERROR), stream(LABELS, START - timedelta(seconds=1), ERROR)
            ),
        ),
        (200, response()),
    ],
)
def test_query_rejects_untrusted_or_missing_evidence(status: int, body: bytes) -> None:
    with patch("apps.api.app.log_evidence.HTTPConnection") as connect:
        result = connect.return_value.getresponse.return_value
        result.status = status
        result.read.return_value = body
        assert checkout_error_log(START, END) is None


def test_loki_unavailable() -> None:
    with patch("apps.api.app.log_evidence.HTTPConnection") as connect:
        connect.return_value.request.side_effect = TimeoutError
        assert checkout_error_log(START, END) is None
        connect.return_value.close.assert_called_once()
