"""Read-only results from the local test runner."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from apps.api.app.config import get_settings
from apps.api.app.incidents import Viewer

router = APIRouter()
MAX_REPORT_BYTES = 131_072
MAX_TEST_DETAILS = 300
Result = Literal["pending", "running", "passed", "failed", "skipped"]


class Check(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Literal["lint", "security", "backend", "frontend"]
    status: Result


class TestResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int = Field(ge=1)
    group: str = Field(pattern=r"^[a-z][a-z0-9_]{0,99}$")
    name: str = Field(pattern=r"^test_[A-Za-z0-9_]{1,119}$")
    status: Result


class VerificationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1]
    run_id: UUID
    status: Literal["running", "passed", "failed", "interrupted"]
    started_at: AwareDatetime
    updated_at: AwareDatetime
    completed_at: AwareDatetime | None
    checks: list[Check] = Field(max_length=4)
    collected: int = Field(ge=0)
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)
    skipped: int = Field(ge=0)
    tests: list[TestResult] = Field(max_length=MAX_TEST_DETAILS)


@router.get("/api/v1/verification")
def latest_verification(service: Viewer, response: Response) -> VerificationReport | None:
    response.headers["Cache-Control"] = "no-store"
    settings = get_settings()
    if service != settings.dashboard_service or settings.verification_report_file is None:
        return None
    try:
        with settings.verification_report_file.open("rb") as report:
            data = report.read(MAX_REPORT_BYTES + 1)
        if len(data) > MAX_REPORT_BYTES:
            raise ValueError
        return VerificationReport.model_validate_json(data)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise HTTPException(503, "Local verification results are unavailable") from None
