"""국내 시장 폭: 하루에 오른 종목과 내린 종목의 수. 순위와 같은 하루 시세(ADR 0042)에서 센다."""

from collections.abc import Iterable
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.market.schemas import Stock

NEAR_LIMIT = 0.29  # 가격 단위 때문에 상한가와 하한가도 꼭 30% 는 아니다
_MARKETS: tuple[tuple[Literal["KOSPI", "KOSDAQ"], str], ...] = (("KOSPI", ".KS"), ("KOSDAQ", ".KQ"))


class MarketMoves(BaseModel):
    market: Literal["KOSPI", "KOSDAQ"]
    advancing: int
    declining: int
    unchanged: int
    surged: int = Field(
        description="29% 이상 오른 종목. 상한가와, 제한이 없는 상장 첫날·정리매매가 여기에 든다"
    )
    plunged: int = Field(description="29% 이상 내린 종목")
    turnover: float = Field(description="거래대금(원)")


class KoreaBreadth(BaseModel):
    source: str
    as_of: date
    stale: bool = Field(description="새로 받지 못해 마지막으로 받은 값을 준다")
    markets: list[MarketMoves]


def count_moves(stocks: Iterable[Stock]) -> list[MarketMoves]:
    """거래가 없던 종목(거래정지)과 등락률을 모르는 종목은 세지 않는다"""
    traded = [(s, s.change_rate) for s in stocks if s.volume > 0 and s.change_rate is not None]
    result = []
    for market, suffix in _MARKETS:
        rates = [rate for stock, rate in traded if stock.code.endswith(suffix)]
        result.append(
            MarketMoves(
                market=market,
                advancing=sum(rate > 0 for rate in rates),
                declining=sum(rate < 0 for rate in rates),
                unchanged=sum(rate == 0 for rate in rates),
                surged=sum(rate >= NEAR_LIMIT for rate in rates),
                plunged=sum(rate <= -NEAR_LIMIT for rate in rates),
                turnover=sum(s.turnover for s, _ in traded if s.code.endswith(suffix)),
            )
        )
    return result
