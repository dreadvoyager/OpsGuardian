import asyncio
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from decimal import ROUND_HALF_UP, Decimal

from fastapi import FastAPI, Request, Response
from prometheus_client import Counter, Gauge, Histogram, make_asgi_app
from pydantic import BaseModel, Field
from starlette.responses import JSONResponse

from services.checkout.src.config import CheckoutSettings, get_settings
from services.checkout.src.log_export import CheckoutError, LogQueue, export_failures

LOGGER = logging.getLogger("checkout")
if not LOGGER.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    LOGGER.addHandler(handler)
LOGGER.setLevel(logging.INFO)
LOGGER.propagate = False

REQUESTS = Counter(
    "http_server_requests_total",
    "Business HTTP requests processed",
    ["service", "environment", "route", "method", "status_class"],
)
DURATION = Histogram(
    "http_server_request_duration_seconds",
    "Business HTTP request duration",
    ["service", "environment", "route", "method"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)
BUILD_INFO = Gauge(
    "service_build_info",
    "Build metadata for the running service",
    ["service", "environment", "version"],
)


class CheckoutRequest(BaseModel):
    sku: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    unit_price_cents: int = Field(gt=0, le=1_000_000)
    quantity: int = Field(ge=1, le=100)
    discount_percent: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5)


class CheckoutResponse(BaseModel):
    checkout_id: str
    sku: str
    subtotal_cents: int
    discount_percent: Decimal
    total_cents: int
    version: str


def calculate_total(request: CheckoutRequest, settings: CheckoutSettings) -> tuple[Decimal, int]:
    if settings.checkout_fault_mode == "absent_discount" and request.discount_percent is None:
        # Deliberate, sandbox-only P0 regression fixture. Do not "fix" without its regression task.
        discount = request.discount_percent / Decimal(100)  # type: ignore[operator]
    else:
        discount = (request.discount_percent or Decimal(0)) / Decimal(100)
    subtotal = request.unit_price_cents * request.quantity
    total = (Decimal(subtotal) * (Decimal(1) - discount)).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP
    )
    return request.discount_percent or Decimal(0), int(total)


def safe_log(settings: CheckoutSettings, **fields: object) -> None:
    record = {
        "service": settings.checkout_service_name,
        "environment": settings.checkout_environment,
        "version": settings.checkout_version,
        **fields,
    }
    LOGGER.info(json.dumps(record, sort_keys=True, separators=(",", ":")))


def create_app(settings: CheckoutSettings | None = None) -> FastAPI:
    selected = settings or get_settings()
    log_queue: LogQueue = asyncio.Queue(maxsize=128)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if not selected.checkout_log_export_enabled:
            yield
            return
        worker = asyncio.create_task(export_failures(log_queue))
        try:
            yield
        finally:
            worker.cancel()
            with suppress(asyncio.CancelledError):
                await worker

    application = FastAPI(
        title="Synthetic checkout service", version=selected.checkout_version, lifespan=lifespan
    )
    application.mount("/metrics", make_asgi_app())
    BUILD_INFO.labels(
        service=selected.checkout_service_name,
        environment=selected.checkout_environment,
        version=selected.checkout_version,
    ).set(1)
    # Export zero errors after restart so verification can distinguish zero from absent metrics.
    REQUESTS.labels(
        service=selected.checkout_service_name,
        environment=selected.checkout_environment,
        route="/checkout",
        method="POST",
        status_class="5xx",
    )

    @application.middleware("http")
    async def observe_business_requests(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path.startswith(("/health/", "/metrics")):
            return await call_next(request)
        started = time.monotonic()
        status_code = 500
        route = "/checkout" if request.url.path == "/checkout" else "unmatched"
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        except Exception as exc:
            request_id = request.headers.get("x-request-id", str(uuid.uuid4()))[:64]
            if selected.checkout_log_export_enabled and route == "/checkout":
                error: CheckoutError = (
                    "type_error" if isinstance(exc, TypeError) else "unexpected_error"
                )
                with suppress(asyncio.QueueFull):
                    log_queue.put_nowait((time.time_ns(), error))
            safe_log(
                selected,
                level="ERROR",
                event="request_failed",
                request_id=request_id,
                route=route,
                error_type=type(exc).__name__,
            )
            return JSONResponse(
                status_code=500,
                content={"code": "CHECKOUT_FAILED", "request_id": request_id},
            )
        finally:
            method = request.method if request.method in {"GET", "POST"} else "OTHER"
            REQUESTS.labels(
                service=selected.checkout_service_name,
                environment=selected.checkout_environment,
                route=route,
                method=method,
                status_class=f"{status_code // 100}xx",
            ).inc()
            DURATION.labels(
                service=selected.checkout_service_name,
                environment=selected.checkout_environment,
                route=route,
                method=method,
            ).observe(time.monotonic() - started)

    @application.get("/health/live")
    def live() -> dict[str, str]:
        return {"status": "live"}

    @application.get("/health/ready")
    def ready() -> dict[str, str]:
        return {"status": "ready", "version": selected.checkout_version}

    @application.post("/checkout", response_model=CheckoutResponse)
    async def checkout(payload: CheckoutRequest) -> CheckoutResponse:
        discount, total = calculate_total(payload, selected)
        if selected.checkout_fault_mode == "absent_discount" and payload.sku == "demo-slow":
            await asyncio.sleep(0.9)
        subtotal = payload.unit_price_cents * payload.quantity
        safe_log(
            selected,
            level="INFO",
            event="checkout_completed",
            route="/checkout",
        )
        return CheckoutResponse(
            checkout_id=str(uuid.uuid4()),
            sku=payload.sku,
            subtotal_cents=subtotal,
            discount_percent=discount,
            total_cents=total,
            version=selected.checkout_version,
        )

    return application


app = create_app()
