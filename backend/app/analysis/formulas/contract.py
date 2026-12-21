"""금액선 계산식의 공통 형태(ADR 0005): OHLCV + 파라미터 → 금액선 목록. 프레임워크·DB·네트워크를 모른다."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import numpy.typing as npt

Kind = Literal["support", "resistance"]
Params = Mapping[str, float]


@dataclass(frozen=True)
class Ohlcv:
    """일봉(날짜 오름차순). 값이 빠진 봉은 NaN. 날짜는 서비스 계층이 봉 번호로 맞춘다"""

    open: npt.NDArray[np.float64]
    high: npt.NDArray[np.float64]
    low: npt.NDArray[np.float64]
    close: npt.NDArray[np.float64]
    volume: npt.NDArray[np.float64]

    def __len__(self) -> int:
        return len(self.close)

    def upto(self, end: int) -> "Ohlcv":
        """end 봉까지(포함) — 그 시점에 알 수 있던 데이터"""
        return Ohlcv(
            *(a[: end + 1] for a in (self.open, self.high, self.low, self.close, self.volume))
        )


@dataclass(frozen=True)
class PriceLine:
    """금액선 하나. 봉 위치는 입력 Ohlcv 의 번호다"""

    price: float
    kind: Kind
    touches: int  # 반응 횟수(묶인 피벗 수)
    first_touch: int
    last_touch: int
    valid_from: int  # 이 봉부터 그 시점 데이터만으로 이 선을 그릴 수 있다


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
