"""손절할 때 잃을 금액으로 살 수량을 정한다. 금액은 사용자만 알아, 손실 1(그 종목의 통화)마다의 수량을 낸다."""

from collections.abc import Sequence

from .formulas import PriceLine

# 응답의 가격은 소수 여섯째 자리까지다. 손절 폭이 이보다 좁으면(아주 싼 코인) 화면의 가격으로 센 손실이 1% 넘게 어긋난다
MIN_LOSS = 1e-4


def quantities_per_loss(lines: Sequence[PriceLine]) -> list[float | None]:
    """계산식 하나의 선마다, 모두 사서 손절가에 팔았을 때 손실의 합이 1 이 되는 수량. 매수선이 아니면 None 이고,
    손절선이 없거나 하나를 손절할 때 평균 MIN_LOSS 보다 적게 잃으면 모두 None

    분할매수는 비중대로 나눈다. 일부 차수만 사고 손절하면 손실은 1 보다 작다"""
    loss_rate = next((line.loss_rate for line in lines if line.kind == "stop"), None)
    if not loss_rate:
        return [None] * len(lines)
    money = 1 / loss_rate  # 이만큼 사면 손절할 때 1 을 잃는다. 분할매수의 손실률은 평균단가 대비다
    quantities = [
        money * (line.buy.weight if line.buy else 1) / line.price if line.kind == "buy" else None
        for line in lines
    ]
    too_narrow = sum(q for q in quantities if q is not None) > 1 / MIN_LOSS
    return [None] * len(lines) if too_narrow else quantities
