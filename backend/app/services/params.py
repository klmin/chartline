"""여러 라우터가 함께 쓰는 요청 값 검사. 틀리면 422"""

import re
from datetime import date, timedelta

from fastapi import HTTPException

MAX_SPAN_DAYS = 3660  # 10년. 봉마다 다시 계산하는 백테스트의 상한이다. 차트는 전체 기간을 준다
DEFAULT_SPAN_DAYS = 365
# yfinance 코드 표기: 005930.KS, AAPL, BRK-B, CL=F, ^GSPC. 이 밖의 문자는 제공처 URL 로 보내지 않는다
CODE_PATTERN = r"^[A-Za-z0-9.\-=^]{1,20}$"
MIN_DATE = date(1970, 1, 1)  # 더 이른 날짜는 워밍업을 빼다가 date 범위를 벗어난다


def date_range(
    start: date | None, end: date, default_days: int, max_days: int | None = None
) -> tuple[date, date]:
    """시작일 기본값과 범위 검사. 틀리면 422"""
    if min(start or end, end) < MIN_DATE:
        raise HTTPException(422, f"날짜는 {MIN_DATE} 부터다")
    start = start or end - timedelta(days=default_days)
    if start > end:
        raise HTTPException(422, "from 이 to 보다 늦다")
    if max_days is not None and (end - start).days > max_days:
        raise HTTPException(422, f"기간은 {max_days // 365}년까지다")
    return start, end


def parse_codes(text: str, limit: int) -> list[str]:
    """대문자로 바꾸고 중복을 뺀다. 빈 조각·틀린 형식·개수 초과는 422"""
    codes = list(dict.fromkeys(text.upper().split(",")))
    if not all(re.fullmatch(CODE_PATTERN, code) for code in codes):
        raise HTTPException(422, "codes 는 시세 코드를 쉼표로 이어 쓴다(005930.KS,AAPL)")
    if len(codes) > limit:
        raise HTTPException(422, f"종목은 {limit}개까지다")
    return codes
