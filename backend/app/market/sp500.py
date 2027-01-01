"""S&P 500 종목 목록(ADR 0039). 위키백과의 표를 옮긴 datasets/s-and-p-500-companies 를 받는다.

CC BY-SA 4.0 이라 저장소에 넣거나 API 로 내보내지 않고 계산할 때만 쓴다."""

import csv
import io
import re

from app.market.http import ProviderError, ResilientHttp

URL = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
TICKER = re.compile(r"[A-Z]{1,5}(\.[A-Z])?")
SIZE = range(490, 516)  # 회사는 500개, 종목은 주식 종류가 여럿인 회사가 있어 조금 더 많다


def to_codes(text: str) -> list[str]:
    """야후 표기(BRK.B → BRK-B). 티커 모양이 아닌 줄은 뺀다"""
    try:
        tickers = [row.get("Symbol") or "" for row in csv.DictReader(io.StringIO(text))]
    except csv.Error:
        return []
    return list(dict.fromkeys(t.replace(".", "-") for t in tickers if TICKER.fullmatch(t)))


class Sp500List:
    name = "sp500-list"

    def __init__(self, http: ResilientHttp) -> None:
        self._http = http

    async def codes(self) -> list[str]:
        codes = to_codes(await self._http.get_text(URL))
        if len(codes) not in SIZE:  # 표가 깨졌다. 일부 종목만의 비율을 S&P 500 이라고 하지 않는다
            raise ProviderError(f"{self.name}: 종목 수가 이상하다({len(codes)})")
        return codes
