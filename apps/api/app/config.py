from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    app_env: Literal["local", "test", "sandbox", "production"] = "local"
    demo_mode: bool = False
    database_url: str = Field(default="", repr=False)
    redis_url: str = Field(default="", repr=False)
    alert_webhook_secret: SecretStr = SecretStr("")
    alert_webhook_secret_file: Path | None = None
    dashboard_secret_file: Path | None = None
    dashboard_service: str = "checkout-demo-fault"
    investigation_prometheus_enabled: bool = False
    investigation_loki_enabled: bool = False
    recovery_approver_secret_file: Path | None = None
    recovery_controller_secret_file: Path | None = None
    verification_report_file: Path | None = None

    @model_validator(mode="after")
    def reject_demo_mode_in_production(self) -> "Settings":
        if self.app_env == "production" and self.demo_mode:
            raise ValueError("demo mode is forbidden in production")
        if self.investigation_loki_enabled and (
            not self.demo_mode or self.app_env not in {"local", "test"}
        ):
            raise ValueError("the local Loki evidence source requires demo mode")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
