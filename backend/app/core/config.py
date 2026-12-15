from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """환경변수로만 읽는 설정. 키·비밀값은 기본값을 두지 않는다."""

    model_config = SettingsConfigDict(extra="ignore")

    market_data_provider: Literal["yfinance", "kis"] = "yfinance"
    cors_allow_origins: list[str] = ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
