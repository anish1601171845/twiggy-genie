"""Application configuration loaded from environment variables.

All secrets come from the environment. In production, placeholder secrets are rejected.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER_SECRETS = {"", "replace-with-generated-secret", "changeme", "secret", "dev-secret"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "evaluation", "production"] = "development"
    database_url: str = "postgresql+asyncpg://twiggy:twiggy@localhost:5432/twiggy"

    jwt_secret: str = "dev-secret"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    eval_token_expire_minutes: int = 240
    refresh_token_expire_days: int = 14

    confirmation_ttl_seconds: int = 300
    high_value_threshold_paise: int = 200_000  # ₹2,000

    # Pricing model (dataset has no fee columns; see datasets/README.md)
    gst_rate_bps: int = 500  # 5.00 % tax on food subtotal
    delivery_fee_band_paise: str = "1:2000,2:3000,3:4000"  # price_band -> delivery fee
    platform_fee_paise: int = 500  # ₹5

    # ETA model
    average_speed_kmph: float = 20.0
    workload_minutes_per_extra_item: int = 2
    workload_cap_minutes: int = 10
    handover_minutes: int = 3

    # Allergen policy: what an EMPTY allergens cell in the dataset means.
    #   "none_declared" -> dataset declares no allergens from its 7-allergen vocabulary
    #   "unknown"       -> treat empty as missing information (strictest)
    allergen_empty_policy: Literal["none_declared", "unknown"] = "none_declared"

    # Clock override for reproducible evaluation (HH:MM, Asia/Kolkata). Empty = real time.
    demo_clock: str = ""

    llm_provider: Literal["gemini", "groq", "openrouter", "openai", "none"] = "gemini"
    llm_model: str = ""
    llm_base_url: str = ""
    gemini_api_key: str = ""
    groq_api_key: str = ""
    openrouter_api_key: str = ""
    openai_api_key: str = ""
    llm_timeout_seconds: float = 20.0

    mcp_url: str = "http://localhost:8000/mcp"
    agent_max_tool_calls: int = 12
    agent_tool_timeout_seconds: float = 20.0

    enable_eval_endpoint: bool = True
    eval_rate_limit_per_minute: int = 120

    order_simulation_mode: Literal["demo", "realistic", "off"] = "demo"
    run_simulator_in_process: bool = True
    simulator_poll_seconds: float = 1.0

    cors_origins: str = "http://localhost:3000"
    mcp_allowed_origins: str = ""  # extra Origins allowed to hit /mcp from browsers
    weather_api_key: str = ""
    weather_enabled: bool = True  # live weather via Open-Meteo (no key needed)

    datasets_dir: str = Field(default="../datasets")
    evals_results_dir: str = Field(default="../evals/results")

    @model_validator(mode="after")
    def _reject_placeholder_secrets(self) -> Settings:
        if self.app_env == "production" and self.jwt_secret in PLACEHOLDER_SECRETS:
            raise ValueError("JWT_SECRET must be set to a strong generated value in production")
        if self.app_env == "production" and self.enable_eval_endpoint:
            raise ValueError("ENABLE_EVAL_ENDPOINT must be false in production; use APP_ENV=evaluation")
        if len(self.jwt_secret) < 32 and self.app_env in ("production", "evaluation"):
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def delivery_fee_by_band(self) -> dict[int, int]:
        out: dict[int, int] = {}
        for part in self.delivery_fee_band_paise.split(","):
            band, fee = part.split(":")
            out[int(band)] = int(fee)
        return out

    @property
    def llm_api_key(self) -> str:
        return {
            "gemini": self.gemini_api_key,
            "groq": self.groq_api_key,
            "openrouter": self.openrouter_api_key,
            "openai": self.openai_api_key,
            "none": "",
        }[self.llm_provider]


@lru_cache
def get_settings() -> Settings:
    return Settings()
