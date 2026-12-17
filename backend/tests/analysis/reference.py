"""지표 정의를 그대로 옮긴 독립 구현(골든 테스트 교차 검증용). TA-Lib·numpy 를 쓰지 않고 파이썬 리스트로 계산한다.

정의 출처: Wilder(1978) RSI, Appel MACD, Bollinger(모표준편차), EMA alpha = 2/(n+1) 에 첫 n 개 SMA 시드.
값이 없는 자리는 None.
"""

import math

Values = list[float | None]


def sma(xs: list[float], n: int) -> Values:
    return [None if i + 1 < n else sum(xs[i + 1 - n : i + 1]) / n for i in range(len(xs))]


def ema(xs: list[float], n: int) -> Values:
    out: Values = [None] * len(xs)
    if len(xs) < n:
        return out
    alpha = 2 / (n + 1)
    prev = sum(xs[:n]) / n
    out[n - 1] = prev
    for i in range(n, len(xs)):
        prev = alpha * xs[i] + (1 - alpha) * prev
        out[i] = prev
    return out


def bbands(xs: list[float], n: int, k: float) -> tuple[Values, Values, Values]:
    upper: Values = [None] * len(xs)
    middle: Values = [None] * len(xs)
    lower: Values = [None] * len(xs)
    for i in range(n - 1, len(xs)):
        window = xs[i + 1 - n : i + 1]
        mean = sum(window) / n
        sd = math.sqrt(sum((x - mean) ** 2 for x in window) / n)  # 모표준편차
        upper[i], middle[i], lower[i] = mean + k * sd, mean, mean - k * sd
    return upper, middle, lower


def rsi(xs: list[float], n: int) -> Values:
    """Wilder: 첫 평균은 처음 n 개 변화의 단순 평균, 이후 avg = (avg * (n-1) + 현재) / n. 상승·하락이 모두 0 이면 정의 없음(None)"""
    out: Values = [None] * len(xs)
    if len(xs) <= n:
        return out
    gains = [max(xs[i] - xs[i - 1], 0.0) for i in range(1, len(xs))]
    losses = [max(xs[i - 1] - xs[i], 0.0) for i in range(1, len(xs))]
    avg_gain, avg_loss = sum(gains[:n]) / n, sum(losses[:n]) / n
    for i in range(n, len(xs)):
        if i > n:
            avg_gain = (avg_gain * (n - 1) + gains[i - 1]) / n
            avg_loss = (avg_loss * (n - 1) + losses[i - 1]) / n
        if avg_gain == 0 and avg_loss == 0:
            out[i] = None
        elif avg_loss == 0:
            out[i] = 100.0
        else:
            out[i] = 100 - 100 / (1 + avg_gain / avg_loss)
    return out


def macd(xs: list[float], fast: int, slow: int, signal: int) -> tuple[Values, Values, Values]:
    """MACD = EMA(fast) - EMA(slow)(각각 처음부터 SMA 시드), 시그널 = MACD 가 나온 뒤의 EMA(signal)"""
    ef, es = ema(xs, fast), ema(xs, slow)
    line: Values = [None if a is None or b is None else a - b for a, b in zip(ef, es, strict=True)]
    start = slow - 1
    sig_tail = ema([v for v in line[start:] if v is not None], signal)
    pad: Values = [None] * start
    sig = pad + sig_tail
    hist: Values = [
        None if a is None or b is None else a - b for a, b in zip(line, sig, strict=True)
    ]
    return line, sig, hist
