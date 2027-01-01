from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# 저장소 루트의 .env(로컬 개발용, 커밋하지 않는다). 셸 환경변수가 파일보다 우선한다.
ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """환경변수(또는 루트 .env)로 읽는 설정. 키·비밀값은 기본값을 두지 않는다."""

    # .env.example 처럼 값을 비워 둔 것은 없는 것으로 본다
    model_config = SettingsConfigDict(env_file=ROOT_ENV_FILE, extra="ignore", env_ignore_empty=True)

    market_data_provider: Literal["yfinance", "kis"] = "yfinance"
    cors_allow_origins: list[str] = ["http://localhost:3000"]
    # 로그인한 사람의 것을 둔다(ADR 0038). 비밀번호가 들어 있어 로그에 넣지 않는다
    database_url: SecretStr | None = None
    # 로그인(ADR 0038). 개인키나 DB 가 없으면 끈다. 개인키는 로그·응답에 넣지 않는다
    auth_issuer: str = "https://auth.klmin.dev"
    auth_client_id: str = "chartline"
    auth_private_key: SecretStr | None = None
    # 앱을 꺼도 오는 가격 알림(ADR 0053)의 서버 키(P-256 PEM). 없으면 그것만 끈다. 로그·응답에 넣지 않는다
    push_private_key: SecretStr | None = None
    push_alerts_enabled: bool = True
    public_url: str = "https://chart.klmin.dev"  # 로그인하고 돌아오는 곳. 끝에 / 를 쓰지 않는다
    # 방문 통계를 볼 사람의 인증 서버 회원번호(sub, ADR 0045). 쉼표로 나눈다. 비우면 아무도 보지 못하고 방문도 모으지 않는다
    admin_subjects: Annotated[frozenset[str], NoDecode] = frozenset()
    # 커뮤니티(ADR 0049). 켜지 않으면 화면과 API 가 없는 것처럼 답한다. writable 을 끄면 읽기만 된다
    community_enabled: bool = False
    community_writable: bool = True
    # 공공데이터포털 인증키(국내 종목 마스터, ADR 0007). 없으면 국내 검색을 끈다. 로그·응답에 넣지 않는다
    data_go_kr_service_key: SecretStr | None = None
    # 한국투자증권 Open API(ADR 0014). 이 앱키로 주문도 되므로 로그·예외·응답에 넣지 않는다
    kis_env: Literal["demo", "real"] = "demo"
    kis_app_key: SecretStr | None = None
    kis_app_secret: SecretStr | None = None
    # 연방기금 선물로 계산한 금리 결정 확률(ADR 0040). 끄면 선물 시세를 받지 않고 확률만 뺀다
    fed_outlook_enabled: bool = True
    # 미국 경제 지표의 값(ADR 0043). 없으면 그 기관의 지표만 뺀다. 로그·예외·응답에 넣지 않는다
    bls_api_key: SecretStr | None = None
    bea_api_key: SecretStr | None = None
    # 국내 공시와 뉴스 검색(ADR 0050). 없으면 그것만 끈다. 로그·예외·응답에 넣지 않는다
    dart_api_key: SecretStr | None = None
    naver_client_id: SecretStr | None = None
    naver_client_secret: SecretStr | None = None
    http_timeout_seconds: float = 10.0

    @field_validator("admin_subjects", mode="before")
    @classmethod
    def split_by_comma(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return {subject.strip() for subject in value.split(",")} - {""}


@lru_cache
def get_settings() -> Settings:
    return Settings()
