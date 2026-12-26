"""금액선 계산식 레지스트리(ADR 0005). API·화면은 이 목록으로 계산식을 켜고 끈다.

새 계산식: contract.Formula 를 만들고 아래 _REGISTRY 에 넣은 뒤 골든·미래 데이터 테스트를 더한다.
"""

from .breakout import BREAKOUT
from .contract import (
    BuySource,
    BuyStep,
    Entry,
    EntryBasis,
    Formula,
    Kind,
    Ohlcv,
    Order,
    Params,
    ParamSpec,
    PivotLevel,
    PivotPeriod,
    PriceLine,
    ProfileLevel,
    Swing,
    VolumeProfile,
)
from .fibonacci import FIBONACCI
from .oversold import OVERSOLD
from .pivot_points import PIVOT_MONTH, PIVOT_WEEK
from .pullback import PULLBACK
from .split_buy import SPLIT_BUY
from .support_resistance import SUPPORT_RESISTANCE
from .volume_profile import VOLUME_PROFILE

_REGISTRY: dict[str, Formula] = {
    f.name: f
    for f in (
        SUPPORT_RESISTANCE,
        SPLIT_BUY,
        FIBONACCI,
        PIVOT_WEEK,
        PIVOT_MONTH,
        VOLUME_PROFILE,
        PULLBACK,
        BREAKOUT,
        OVERSOLD,
    )
}


def get(name: str) -> Formula:
    """이름으로 찾는다. 없으면 KeyError"""
    return _REGISTRY[name]


def all_formulas() -> list[Formula]:
    return list(_REGISTRY.values())


__all__ = [
    "BuySource",
    "BuyStep",
    "Entry",
    "EntryBasis",
    "Formula",
    "Kind",
    "Ohlcv",
    "Order",
    "ParamSpec",
    "Params",
    "PivotLevel",
    "PivotPeriod",
    "PriceLine",
    "ProfileLevel",
    "Swing",
    "VolumeProfile",
    "all_formulas",
    "get",
]
