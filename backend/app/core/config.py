from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# 저장소 루트의 .env(로컬 개발용, 커밋하지 않는다). 셸 환경변수가 파일보다 우선한다.
ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """환경변수(또는 루트 .env)로 읽는 설정. 키·비밀값은 기본값을 두지 않는다."""

    model_config = SettingsConfigDict(env_file=ROOT_ENV_FILE, extra="ignore")

    market_data_provider: Literal["yfinance", "kis"] = "yfinance"
    cors_allow_origins: list[str] = ["http://localhost:3000"]
    # 로그인한 사람의 것을 둔다(ADR 0038). 비밀번호가 들어 있어 로그에 넣지 않는다
    database_url: SecretStr | None = None
    # 공공데이터포털 인증키(국내 종목 마스터, ADR 0007). 없으면 국내 검색을 끈다. 로그·응답에 넣지 않는다
    data_go_kr_service_key: SecretStr | None = None
    # 한국투자증권 Open API(ADR 0014). 이 앱키로 주문도 되므로 로그·예외·응답에 넣지 않는다
    kis_env: Literal["demo", "real"] = "demo"
    kis_app_key: SecretStr | None = None
    kis_app_secret: SecretStr | None = None
    http_timeout_seconds: float = 10.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
