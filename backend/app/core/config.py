from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# 저장소 루트의 .env(로컬 개발용, 커밋하지 않는다). 셸 환경변수가 파일보다 우선한다.
ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """환경변수(또는 루트 .env)로 읽는 설정. 키·비밀값은 기본값을 두지 않는다."""

    model_config = SettingsConfigDict(env_file=ROOT_ENV_FILE, extra="ignore")

    market_data_provider: Literal["yfinance", "kis"] = "yfinance"
    cors_allow_origins: list[str] = ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
