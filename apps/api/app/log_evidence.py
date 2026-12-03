"""Read a bounded set of sandbox checkout errors from the internal log store."""

import json
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlencode

MAX_RESPONSE_BYTES = 16_384
LOG_LIMIT = 10
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
ERROR_SUMMARIES = {
    "type_error": "Checkout logged a TypeError during the incident window.",
    "unexpected_error": "Checkout logged an unexpected error during the incident window.",
}


def unix_ns(at: datetime) -> int:
    elapsed = at - EPOCH
    return (elapsed.days * 86_400 + elapsed.seconds) * 10**9 + elapsed.microseconds * 1000


def extract_sample(
    body: bytes, labels: dict[str, str], start_ns: int, end_ns: int
) -> tuple[datetime, str] | None:
    data = json.loads(body)
    if data["status"] != "success" or data["data"]["resultType"] != "streams":
        return None
    streams = data["data"]["result"]
    if not isinstance(streams, list) or len(streams) > LOG_LIMIT:
        return None
    samples: list[tuple[int, str]] = []
    for stream in streams:
        if not isinstance(stream, dict) or not isinstance(stream.get("stream"), dict):
            continue
        if any(stream["stream"].get(key) != value for key, value in labels.items()):
            continue
        rows = stream.get("values")
        if not isinstance(rows, list) or len(rows) > LOG_LIMIT:
            return None
        for row in rows:
            if not isinstance(row, list) or len(row) not in {2, 3}:
                continue
            timestamp, line = row[:2]
            if (
                not isinstance(timestamp, str)
                or not timestamp.isascii()
                or not timestamp.isdecimal()
            ):
                continue
            if len(timestamp) > 19 or not start_ns <= int(timestamp) < end_ns:
                continue
            if not isinstance(line, str) or len(line) > 256:
                continue
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(record, dict) or set(record) != {"event", "route", "error"}:
                continue
            error = record["error"]
            if (
                record["event"] == "request_failed"
                and record["route"] == "/checkout"
                and isinstance(error, str)
                and error in ERROR_SUMMARIES
            ):
                samples.append((int(timestamp), ERROR_SUMMARIES[error]))
    if not samples or len(samples) > LOG_LIMIT:
        return None
    timestamp_ns, summary = max(samples)
    return EPOCH + timedelta(microseconds=timestamp_ns // 1000), summary


def checkout_error_log(start: datetime, end: datetime) -> tuple[datetime, str] | None:
    # The fixture and tenant are fixed. Loki receives no arbitrary query text or browser input.
    labels = {"service_name": "checkout-demo-fault", "deployment_environment_name": "sandbox"}
    selector = "{" + ",".join(f'{key}="{value}"' for key, value in labels.items()) + "}"
    start_ns, end_ns = unix_ns(start), unix_ns(end)
    query = urlencode(
        {
            "query": selector,
            "start": start_ns,
            "end": end_ns,
            "limit": LOG_LIMIT,
            "direction": "backward",
        }
    )
    connection = HTTPConnection("loki", 3100, timeout=2)
    try:
        connection.request("GET", f"/loki/api/v1/query_range?{query}")
        response = connection.getresponse()
        if response.status != 200:
            return None
        body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            return None
        return extract_sample(body, labels, start_ns, end_ns)
    except (OSError, HTTPException, KeyError, TypeError, ValueError, RecursionError):
        return None
    finally:
        connection.close()
