"""금액선 계산식의 공통 형태(ADR 0005): OHLCV + 파라미터 → 금액선 목록. 프레임워크·DB·네트워크를 모른다."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import numpy.typing as npt

Kind = Literal[
    "support",
    "resistance",
    "buy",
    "stop",
    "target",
    "fibonacci",
    "pivot_point",
    "volume_profile",
]
PivotLevel = Literal["R2", "R1", "P", "S1", "S2"]
ProfileLevel = Literal["VAH", "POC", "VAL"]
Dates = npt.NDArray[np.datetime64]
BuySource = Literal["support", "atr"]
EntryBasis = Literal["ma", "high", "rsi"]
Order = Literal[
    "limit", "stop"
]  # limit: 내려와 닿으면 산다(지정가), stop: 올라서 넘으면 산다(예약 매수)
Params = Mapping[str, float]


@dataclass(frozen=True)
class Ohlcv:
    """일봉(날짜 오름차순). 값이 빠진 봉은 NaN(계산식이 빼고 계산한다). 결과의 봉 번호는 서비스 계층이 날짜로 바꾼다"""

    open: npt.NDArray[np.float64]
    high: npt.NDArray[np.float64]
    low: npt.NDArray[np.float64]
    close: npt.NDArray[np.float64]
    volume: npt.NDArray[np.float64]
    dates: Dates | None = None  # 봉별 날짜(일 단위). 주·월 경계가 필요한 계산식만 쓴다(ADR 0016)

    def __len__(self) -> int:
        return len(self.close)

    def take(self, rows: "npt.NDArray[np.intp] | slice[int, int, None]") -> "Ohlcv":
        """고른 봉만(봉 번호 배열 또는 슬라이스)"""
        return Ohlcv(
            self.open[rows],
            self.high[rows],
            self.low[rows],
            self.close[rows],
            self.volume[rows],
            None if self.dates is None else self.dates[rows],
        )

    def upto(self, end: int) -> "Ohlcv":
        """end 봉까지(포함) — 그 시점에 알 수 있던 데이터"""
        return self.take(slice(0, end + 1))


@dataclass(frozen=True)
class BuyStep:
    """분할매수 한 차수(ADR 0011)"""

    step: int  # 1 부터
    weight: float  # 전체 매수 금액 중 비율(모든 차수의 합 1)
    average_price: float  # 1차부터 이 차수까지 모두 샀을 때 평균단가
    source: BuySource  # 가격의 출처: 지지선, 또는 ATR 간격으로 채움


@dataclass(frozen=True)
class Entry:
    """매매 방식 계산식의 매수가 근거(ADR 0021~0023)"""

    basis: EntryBasis  # ma: 이동평균, high: 최고가, rsi: RSI 가 과매도 기준을 다시 넘는 가격
    period: int  # 봉 수


@dataclass(frozen=True)
class Swing:
    """되돌림 선이 나누는 구간(ADR 0015). 봉 위치는 입력 Ohlcv 의 번호다"""

    ratio: float  # 0 은 도착점, 1 은 시작점
    start: int
    start_price: float
    end: int  # 시작점보다 나중 봉
    end_price: float
    truncated: bool  # 시작점이 창의 첫 봉이라 실제 시작은 더 과거일 수 있다


@dataclass(frozen=True)
class PivotPeriod:
    """피벗 포인트를 계산한 끝난 기간(ADR 0016). 봉 위치는 입력 Ohlcv 의 번호다"""

    level: PivotLevel
    start: int
    end: int  # 기간의 마지막 봉
    bars: int  # 계산에 쓴 봉 수(휴장·빠진 봉은 세지 않는다)
    high: float
    low: float
    close: float


@dataclass(frozen=True)
class VolumeProfile:
    """매물대를 계산한 구간(ADR 0017)과 가격대별 거래량(ADR 0019). 구간의 끝은 기준 봉이다"""

    level: ProfileLevel  # POC 최다 거래 가격, VAH·VAL 70% 구간의 위·아래 끝
    start: int  # 구간의 첫 봉(입력 Ohlcv 의 번호)
    value_area_share: float  # VAL~VAH 에 실제로 든 거래량 비율(0.7 이상)
    low: float  # 구간의 최저가. low~high 를 같은 폭으로 나눈 칸이 shares 다
    high: float
    shares: tuple[float, ...]  # 낮은 가격의 칸부터, 전체 거래량에서 차지하는 비율(합 1)


@dataclass(frozen=True)
class PriceLine:
    """금액선 하나. 봉 위치는 입력 Ohlcv 의 번호다. 종류에 해당하지 않는 값은 None"""

    price: float
    kind: Kind
    touches: int | None  # 반응 횟수(묶인 피벗 수)
    first_touch: int | None
    last_touch: int | None
    # min_touches 번째 반응이 확정된 봉. 가격은 기준 시점까지 묶인 피벗 전체의 평균이라 그날의 선 가격과 다를 수 있다
    # (봉별 선 이력은 봉마다 다시 계산한다 — ADR 0009 5항). 지지선에서 오지 않은 매수·손절·목표선과 매물대는 기준 봉,
    # 되돌림 선은 구간의 도착점(ADR 0015 6항), 피벗 포인트는 기간이 끝난 것을 알게 된 봉(ADR 0016 7항)
    valid_from: int
    buy: BuyStep | None = None  # kind="buy": 분할매수
    entry: Entry | None = None  # kind="buy": 매매 방식 계산식
    # kind="stop": 산 가격(분할매수는 모두 산 평균단가) 대비 손실률(0.08 = 8%)
    loss_rate: float | None = None
    gain_rate: float | None = None  # kind="target": 산 가격 대비 수익률
    swing: Swing | None = None  # kind="fibonacci"
    pivot: PivotPeriod | None = None  # kind="pivot_point"
    profile: VolumeProfile | None = None  # kind="volume_profile"


@dataclass(frozen=True)
class ParamSpec:
    name: str
    default: float
    min: float
    max: float
    description: str
    integer: bool = False


@dataclass(frozen=True)
class Formula:
    """레지스트리에 등록하는 계산식. 계산이 바뀌면 version 을 올린다(저장·캐시된 옛 결과를 쓰지 않게)"""

    name: str
    version: int
    title: str
    params: tuple[ParamSpec, ...]
    compute: Callable[[Ohlcv, Params], list[PriceLine]] = field(repr=False)
    # 마지막 봉 시점 값을 내는 데 필요한 최근 봉 수(워밍업 포함). 서비스는 이만큼만 받아 계산한다
    history_bars: Callable[[dict[str, float]], int] = field(repr=False)
    # 매수가 하나에 손절선·목표선을 내는 매매 방식의 매수 방식. 정하면 백테스트할 수 있다(ADR 0024).
    # 파라미터에 trade.TRADE_PARAMS 가 있어야 한다
    order: Order | None = None

    def resolve(self, overrides: Params | None = None) -> dict[str, float]:
        """기본값에 덮어쓸 값을 합친다. 모르는 이름·범위 밖·정수 자리의 소수는 ValueError"""
        given = dict(overrides or {})
        specs = {p.name: p for p in self.params}
        unknown = sorted(set(given) - set(specs))
        if unknown:
            raise ValueError(f"{self.name}: 모르는 파라미터 {', '.join(unknown)}")
        out: dict[str, float] = {}
        for spec in self.params:
            value = given.get(spec.name, spec.default)
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise ValueError(f"{self.name}.{spec.name} 는 숫자여야 한다: {value!r}")
            if not np.isfinite(value) or not spec.min <= value <= spec.max:
                raise ValueError(
                    f"{self.name}.{spec.name} 는 {spec.min}~{spec.max} 이어야 한다: {value}"
                )
            if spec.integer and value != int(value):
                raise ValueError(f"{self.name}.{spec.name} 는 정수여야 한다: {value}")
            out[spec.name] = int(value) if spec.integer else float(value)
        return out

    def __call__(self, ohlcv: Ohlcv, overrides: Params | None = None) -> list[PriceLine]:
        return self.compute(ohlcv, self.resolve(overrides))
