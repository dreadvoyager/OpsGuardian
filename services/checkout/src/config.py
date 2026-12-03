from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class CheckoutSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    app_env: Literal["local", "test", "sandbox", "production"] = "local"
    demo_mode: bool = False
    checkout_service_name: str = "checkout-demo"
    checkout_environment: str = "sandbox"
    checkout_version: str = "development"
    checkout_fault_mode: Literal["none", "absent_discount"] = "none"
    checkout_log_export_enabled: bool = False

    @model_validator(mode="after")
    def constrain_fault_fixture(self) -> "CheckoutSettings":
        if self.checkout_fault_mode != "none" and (
            not self.demo_mode or self.app_env not in {"local", "test", "sandbox"}
        ):
            raise ValueError("fault fixtures require explicit demo mode in a safe environment")
        if self.checkout_log_export_enabled and (
            not self.demo_mode
            or self.app_env not in {"local", "test", "sandbox"}
            or self.checkout_environment != "sandbox"
            or self.checkout_service_name != "checkout-demo-fault"
        ):
            raise ValueError("log export requires the sandbox checkout demo fixture")
        return self


@lru_cache
def get_settings() -> CheckoutSettings:
    return CheckoutSettings()
