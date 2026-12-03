"""Best-effort export of allowlisted sandbox diagnostics over OTLP/HTTP."""

import asyncio
import json
import logging
from http.client import HTTPConnection, HTTPException
from typing import Literal

CheckoutError = Literal["type_error", "unexpected_error"]
LogQueue = asyncio.Queue[tuple[int, CheckoutError]]
LOGGER = logging.getLogger(__name__)


def send_failure(timestamp_ns: int, error: CheckoutError) -> None:
    # Keep request-controlled data out of the exported record, including request IDs.
    labels = {"service.name": "checkout-demo-fault", "deployment.environment.name": "sandbox"}
    attributes = [{"key": key, "value": {"stringValue": value}} for key, value in labels.items()]
    record = {
        "timeUnixNano": str(timestamp_ns),
        "severityNumber": 17,
        "body": {
            "stringValue": json.dumps(
                {"event": "request_failed", "route": "/checkout", "error": error},
                separators=(",", ":"),
            )
        },
    }
    payload = {
        "resourceLogs": [
            {"resource": {"attributes": attributes}, "scopeLogs": [{"logRecords": [record]}]}
        ]
    }
    connection = HTTPConnection("otel-collector", 4318, timeout=1)
    try:
        connection.request(
            "POST", "/v1/logs", json.dumps(payload), {"Content-Type": "application/json"}
        )
        if connection.getresponse().status != 200:
            LOGGER.warning("Checkout diagnostic export returned an error")
    except (OSError, HTTPException):
        LOGGER.warning("Checkout diagnostic export is unavailable")
    finally:
        connection.close()


async def export_failures(queue: LogQueue) -> None:
    while True:
        timestamp_ns, error = await queue.get()
        await asyncio.to_thread(send_failure, timestamp_ns, error)
