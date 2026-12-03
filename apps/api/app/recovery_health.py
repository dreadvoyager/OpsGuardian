"""Independent recovery gate for the local checkout fixture."""

from datetime import datetime

from apps.api.app.investigation import query_prometheus

WINDOW_SECONDS = 30
DEADLINE_SECONDS = 90


def deployment_version(image_id: str) -> str:
    return f"recovery-{image_id.removeprefix('sha256:')}"


def verified_healthy(image_id: str, now: datetime) -> bool:
    # image_id has already passed the exact SHA-256 schema. All other labels are fixed.
    fixture = 'job="checkout",fixture="fault",instance="checkout-fault:8000"'
    route = (
        f'{fixture},service="checkout-demo-fault",environment="sandbox",'
        'route="/checkout",method="POST"'
    )
    up = f"up{{{fixture}}}"
    build = f'service_build_info{{{fixture},version="{deployment_version(image_id)}"}}'
    process = f"process_start_time_seconds{{{fixture}}}"
    window = f"[{WINDOW_SECONDS}s]"
    count = f"sum(increase(http_server_requests_total{{{route}}}{window}))"
    errors = f'sum(increase(http_server_requests_total{{{route},status_class="5xx"}}{window}))'
    bucket = f"http_server_request_duration_seconds_bucket{{{route}}}{window}"
    latency = f"histogram_quantile(0.95, sum by (le) (rate({bucket})))"
    checks = (
        f"min_over_time({up}{window}) == 1",
        f"count_over_time({up}{window}) >= 14",
        f"time() - timestamp({up}) <= 4",
        f"min_over_time({build}{window}) == 1",
        f"count_over_time({build}{window}) >= 14",
        f"time() - timestamp({build}) <= 4",
        f"changes({process}{window}) == 0",
        f"{count} >= 30",
        f"{errors} / {count} < 0.01",
        f"{latency} < 0.8",
    )
    query = "vector(1)" + "".join(f" and on () ({check})" for check in checks)
    return query_prometheus(query, now) == 1
