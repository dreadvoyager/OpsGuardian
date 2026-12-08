"""Measure authenticated list and detail reads on the local sandbox."""

import argparse
import base64
import csv
import json
import math
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from time import monotonic, sleep
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
PORT = 8080
LIST = "/api/v1/incidents?limit=25"
PAUSE_SECONDS = 0.5


def read(connection: HTTPConnection, url: str, headers: dict[str, str]) -> tuple[int, bytes]:
    connection.request("GET", url, headers=headers)
    response = connection.getresponse()
    data = response.read(131_073)
    if len(data) > 131_072:
        raise ValueError("Oversized benchmark response")
    return response.status, data


def collect(end: float, detail: str, headers: dict[str, str]) -> list[tuple[str, int, float]]:
    connection = HTTPConnection("127.0.0.1", PORT, timeout=2)
    results = []
    index = 0
    try:
        while (start := monotonic()) < end:
            name, url = ("list", LIST) if index % 2 == 0 else ("detail", detail)
            try:
                status, _ = read(connection, url, headers)
            except (OSError, HTTPException, ValueError):
                status = 0
                connection.close()
            results.append((name, status, (monotonic() - start) * 1000))
            index += 1
            sleep(max(0, min(start + PAUSE_SECONDS, end) - monotonic()))
    finally:
        connection.close()
    return results


def summary(results: list[tuple[str, int, float]], route: str) -> dict[str, int | float | None]:
    matching = [(status, ms) for name, status, ms in results if name == route]
    elapsed = sorted(ms for status, ms in matching if status == 200)
    return {
        "samples": len(matching),
        "failures": len(matching) - len(elapsed),
        "p50_ms": round(elapsed[math.ceil(len(elapsed) * 0.50) - 1], 2) if elapsed else None,
        "p95_ms": round(elapsed[math.ceil(len(elapsed) * 0.95) - 1], 2) if elapsed else None,
        "max_ms": round(elapsed[-1], 2) if elapsed else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--viewers", type=int, default=10)
    args = parser.parse_args()
    if not 2 <= args.seconds <= 300 or not 1 <= args.viewers <= 10:
        parser.error("Use 2 to 300 seconds and 1 to 10 viewers.")

    try:
        token = (ROOT / ".local/dashboard-token").read_text().strip()
        credential = base64.b64encode(f"viewer:{token}".encode()).decode()
        headers = {"Authorization": f"Basic {credential}"}
        with closing(HTTPConnection("127.0.0.1", PORT, timeout=2)) as connection:
            status, data = read(connection, LIST, headers)
        if status != 200:
            raise ValueError
        incident = UUID(json.loads(data)["items"][0]["id"])
    except (OSError, HTTPException, ValueError, KeyError, IndexError, TypeError):
        parser.exit(1, "Benchmark needs the local dashboard and at least one incident.\n")

    detail = f"/api/v1/incidents/{incident}"
    started = datetime.now(UTC)
    with ThreadPoolExecutor(max_workers=args.viewers) as workers:
        end = monotonic() + args.seconds
        jobs = [workers.submit(collect, end, detail, headers) for _ in range(args.viewers)]
        results = [record for job in jobs for record in job.result()]

    output = ROOT / ".local" / "benchmarks"
    output.mkdir(mode=0o700, exist_ok=True)
    artifact = output / f"reads-{started:%Y%m%dT%H%M%S%fZ}.csv"
    with artifact.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("endpoint", "status", "elapsed_ms"))
        writer.writerows(results)
    report = {route: summary(results, route) for route in ("list", "detail")}
    print(
        json.dumps(
            {
                "seconds": args.seconds,
                "viewers": args.viewers,
                "results": report,
                "raw_csv": str(artifact.relative_to(ROOT)),
            },
            indent=2,
        )
    )
    if any(not route["samples"] or route["failures"] for route in report.values()):
        parser.exit(1, "One or more benchmark requests failed.\n")


if __name__ == "__main__":
    main()
