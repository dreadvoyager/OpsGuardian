from typing import Literal

from fastapi import FastAPI, Response, status
from pydantic import BaseModel
from sqlalchemy import create_engine, text
from starlette.staticfiles import StaticFiles

from apps.api.app.alerts import router as alert_router
from apps.api.app.audit_export import router as export_router
from apps.api.app.config import Settings, get_settings
from apps.api.app.incidents import dashboard_dist
from apps.api.app.incidents import router as incident_router
from apps.api.app.investigation import router as investigation_router
from apps.api.app.recovery import router as recovery_router
from apps.api.app.verification import router as verification_router


class LiveStatus(BaseModel):
    status: Literal["live"] = "live"


class DependencyStatus(BaseModel):
    database: Literal["ready", "unavailable"]


class ReadyStatus(BaseModel):
    status: Literal["ready", "degraded"]
    dependencies: DependencyStatus


def database_is_ready(settings: Settings) -> bool:
    if not settings.database_url:
        return False
    try:
        engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=1)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        engine.dispose()
    except Exception:  # dependency details must not escape the readiness response
        return False
    return True


def create_app() -> FastAPI:
    application = FastAPI(title="OpsGuardian control plane", version="0.1.0")
    application.include_router(alert_router)
    application.include_router(incident_router)
    application.include_router(export_router)
    application.include_router(investigation_router)
    application.include_router(recovery_router)
    application.include_router(verification_router)
    assets = dashboard_dist / "assets"
    if assets.is_dir():
        application.mount(
            "/dashboard/assets", StaticFiles(directory=assets), name="dashboard-assets"
        )

    @application.get("/health/live", response_model=LiveStatus)
    def live() -> LiveStatus:
        return LiveStatus()

    @application.get("/health/ready", response_model=ReadyStatus)
    def ready(response: Response) -> ReadyStatus:
        database_ready = database_is_ready(get_settings())
        if not database_ready:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadyStatus(
            status="ready" if database_ready else "degraded",
            dependencies=DependencyStatus(database="ready" if database_ready else "unavailable"),
        )

    return application


app = create_app()
