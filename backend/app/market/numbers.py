import math


def finite(text: str | None) -> float | None:
    """제공처가 글자로 준 수. 비었거나 "-" 처럼 수가 아니면 None"""
    try:
        value = float((text or "").replace(",", ""))
    except ValueError:
        return None
    return value if math.isfinite(value) else None
