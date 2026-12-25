"""매물대(ADR 0017): 최근 lookback 봉의 하루 거래량을 저가~고가에 고르게 나눠, 최다 거래 가격과 70% 구간을 낸다.
칸별 거래량은 가로 막대로 그린다(ADR 0019)."""

from functools import partial

import numpy as np
import numpy.typing as npt

from .bars import on_complete_bars
from .contract import Formula, Ohlcv, Params, ParamSpec, PriceLine, ProfileLevel, VolumeProfile

BINS = 50
VALUE_AREA = 0.7
MIN_WIDTH = 0.01  # 종가 대비 구간 폭
TOP_BARS = 20  # 거래량 상위 1/20(5%, 올림)의 봉이
MAX_TOP_SHARE = 0.5  # 이보다 많이 차지하면 며칠이 결과를 정한다
DIGITS = 9  # 이론상 같은 칸이 소수 끝자리로 갈리지 않게 비교 전에 반올림한다

type Floats = npt.NDArray[np.float64]


def volume_profile(ohlcv: Ohlcv, params: Params) -> list[PriceLine]:
    """마지막 봉 시점의 VAH·POC·VAL. 낼 수 없으면 빈 목록"""
    return on_complete_bars(ohlcv, lambda bars: _lines(bars, int(params["lookback"])))


def _lines(bars: Ohlcv, lookback: int) -> list[PriceLine]:
    first = len(bars) - lookback
    if first < 0:
        return []
    window = bars.take(slice(first, len(bars)))
    lowest, highest = float(window.low.min()), float(window.high.max())
    if lowest <= 0 or highest - lowest < MIN_WIDTH * window.close[-1]:
        return []
    if not _reliable(window.volume):
        return []

    edges = np.linspace(lowest, highest, BINS + 1)
    volumes = _distribute(window, edges)
    volumes /= volumes.max()
    poc = int(np.argmax(np.round(volumes, DIGITS)))  # 같으면 낮은 칸
    bottom, top = _value_area(volumes, poc)
    shares = volumes / volumes.sum()
    profile = partial(
        VolumeProfile,
        start=first,
        value_area_share=float(shares[bottom : top + 1].sum()),
        low=lowest,
        high=highest,
        shares=tuple(shares.tolist()),
    )
    levels: tuple[tuple[ProfileLevel, float], ...] = (
        ("VAH", float(edges[top + 1])),
        ("POC", float(edges[poc] + edges[poc + 1]) / 2),
        ("VAL", float(edges[bottom])),
    )
    return [
        PriceLine(
            price=price,
            kind="volume_profile",
            touches=None,
            first_touch=None,
            last_touch=None,
            valid_from=len(bars) - 1,
            profile=profile(level=level),
        )
        for level, price in levels
    ]


def _reliable(volume: Floats) -> bool:
    """거래량이 모두 있고(0 은 괜찮다) 며칠에 몰려 있지 않은지"""
    total = volume.sum()  # 빠진 값이 있으면 NaN → 아래 비교가 거짓
    count = -(-len(volume) // TOP_BARS)  # 올림
    top = np.sort(volume)[-count:].sum()
    return bool(total > 0 and top <= MAX_TOP_SHARE * total)


def _distribute(bars: Ohlcv, edges: Floats) -> Floats:
    """칸마다 봉의 저가~고가와 겹친 길이만큼 거래량을 준다. 고가=저가인 봉은 그 가격의 칸에 모두 넣는다"""
    height = bars.high - bars.low
    flat = height <= 0
    low, high = bars.low[~flat, None], bars.high[~flat, None]
    overlap = np.clip(np.minimum(high, edges[1:]) - np.maximum(low, edges[:-1]), 0, None)
    out: Floats = (overlap / (high - low) * bars.volume[~flat, None]).sum(axis=0)
    # 경계의 가격은 위 칸, 구간의 최고가는 마지막 칸. 경계의 소수 오차로 아래 칸에 들어가지 않게 조금 낮춰 찾는다
    starts = edges - (edges[-1] - edges[0]) * 10**-DIGITS
    cells = np.minimum(np.searchsorted(starts, bars.low[flat], side="right") - 1, BINS - 1)
    np.add.at(out, cells, bars.volume[flat])
    return out


def _value_area(volumes: Floats, poc: int) -> tuple[int, int]:
    """POC 에서 위아래 이웃 가운데 큰 쪽(같으면 아래)을 더해 70% 가 되는 칸 범위(양 끝 포함)"""
    ranks = [
        -1.0,
        *np.round(volumes, DIGITS).tolist(),
        -1.0,
    ]  # 크기 비교용. 양 끝 밖은 고르지 않는다
    target = VALUE_AREA * volumes.sum() - 10**-DIGITS
    bottom = top = poc
    while volumes[bottom : top + 1].sum() < target:  # 반올림 오차가 쌓이지 않게 원래 값으로 더한다
        if (
            ranks[top + 2] > ranks[bottom]
        ):  # ranks 는 한 칸 밀려 있다: 위 이웃 top+1, 아래 이웃 bottom-1
            top += 1
        else:
            bottom -= 1
    return bottom, top


VOLUME_PROFILE = Formula(
    name="volume_profile",
    version=1,
    title="매물대",
    params=(ParamSpec("lookback", 120, 20, 500, "거래량을 모으는 최근 봉 수", integer=True),),
    compute=volume_profile,
    history_bars=lambda params: int(params["lookback"]),
)
