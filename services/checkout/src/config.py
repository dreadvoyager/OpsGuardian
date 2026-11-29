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

    @model_validator(mode="after")
    def constrain_fault_fixture(self) -> "CheckoutSettings":
        if self.checkout_fault_mode != "none" and (
            not self.demo_mode or self.app_env not in {"local", "test", "sandbox"}
        ):
            raise ValueError("fault fixtures require explicit demo mode in a safe environment")
        return self


@lru_cache
def get_settings() -> CheckoutSettings:
    return CheckoutSettings()
