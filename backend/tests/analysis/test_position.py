from dataclasses import replace

import pytest

from app.analysis.formulas import PriceLine
from app.analysis.formulas.contract import Entry
from app.analysis.formulas.split_buy import SPLIT_BUY, ladder
from app.analysis.formulas.trade import trade_lines
from app.analysis.position import quantities_per_loss


def loss_at_stop(lines: list[PriceLine], quantities: list[float | None], steps: int) -> float:
    stop = next(line.price for line in lines if line.kind == "stop")
    bought = [(line.price, q) for line, q in zip(lines, quantities, strict=True) if q is not None]
    return sum(q * (price - stop) for price, q in bought[:steps])


def test_single_buy_by_hand() -> None:
    """100 에 사서 95 에 팔면 한 주에 5 를 잃는다 → 손실 1 마다 0.2주"""
    params = {"stop": 1.0, "reward": 2.0}
    lines = trade_lines(100, Entry("ma", 20), end=0, atr_end=5, close_end=100, params=params)
    assert quantities_per_loss(lines) == [pytest.approx(0.2), None, None]


@pytest.mark.parametrize("ramp", [0.0, 1.0])
def test_split_buy_loses_one_when_all_steps_are_bought(ramp: float) -> None:
    params = SPLIT_BUY.resolve({"ramp": ramp})
    lines = ladder([], end=0, atr_end=3, close_end=100, params=params)
    quantities = quantities_per_loss(lines)

    assert loss_at_stop(lines, quantities, 3) == pytest.approx(1)
    assert 0 < loss_at_stop(lines, quantities, 1) < loss_at_stop(lines, quantities, 2) < 1
    spent = [line.price * q for line, q in zip(lines, quantities, strict=True) if q is not None]
    assert [money / sum(spent) for money in spent] == pytest.approx(
        [line.buy.weight for line in lines if line.buy]
    )


def test_none_without_stop() -> None:
    """손절가가 0 이하라 내지 않은 종목, 지지·저항선"""
    buy = PriceLine(1, "buy", None, None, None, 0)
    support = PriceLine(1, "support", 2, 0, 0, 0)
    assert quantities_per_loss([buy]) == [None]
    assert quantities_per_loss([support]) == [None]
    assert quantities_per_loss([]) == []


@pytest.mark.parametrize(("price", "known"), [(3e-6, False), (1e-3, False), (0.01, True)])
def test_none_if_stop_is_lost_in_rounding(price: float, known: bool) -> None:
    """2026-12 SHIB-USD 는 약 3e-6 이다. 응답의 가격은 소수 여섯째 자리라 매수가와 손절가가 같아 보인다"""
    params = SPLIT_BUY.resolve()
    lines = ladder([], end=0, atr_end=price * 0.03, close_end=price, params=params)
    quantities = quantities_per_loss(lines)
    assert len(quantities) == 4
    assert any(quantities) is known
    if known:
        rounded = [replace(line, price=round(line.price, 6)) for line in lines]
        assert loss_at_stop(rounded, quantities, 3) == pytest.approx(1, abs=0.01)
