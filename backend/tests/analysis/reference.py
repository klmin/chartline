"""지표 정의를 그대로 옮긴 독립 구현(골든 테스트 교차 검증용). TA-Lib·numpy 를 쓰지 않고 파이썬 리스트로 계산한다.

정의 출처: Wilder(1978) RSI, Appel MACD, Bollinger(모표준편차), EMA alpha = 2/(n+1) 에 첫 n 개 SMA 시드.
값이 없는 자리는 None.
"""

import math
from collections.abc import Callable
from datetime import date, timedelta
from fractions import Fraction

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


def stochastic(
    high: list[float], low: list[float], close: list[float], n: int, smooth: int, signal: int
) -> tuple[Values, Values]:
    """Slow %K·%D(Lane). 창의 최고·최저가 같으면 정의 없음(None)이고, 그 봉이 든 평균도 None.
    %K 도 %D 창이 차는 봉부터만 준다(TA-Lib 과 같은 표시 규칙)"""

    def mean(xs: Values, m: int, i: int) -> float | None:
        window = xs[i + 1 - m : i + 1] if i + 1 >= m else []
        known = [x for x in window if x is not None]
        return sum(known) / m if len(known) == m else None

    size = len(close)
    fast: Values = [None] * size
    for i in range(n - 1, size):
        top, bottom = max(high[i + 1 - n : i + 1]), min(low[i + 1 - n : i + 1])
        if top != bottom:
            fast[i] = 100 * (close[i] - bottom) / (top - bottom)
    k = [mean(fast, smooth, i) for i in range(size)]
    d = [mean(k, signal, i) for i in range(size)]
    first = n + smooth + signal - 3
    return [v if i >= first else None for i, v in enumerate(k)], d


def ichimoku(
    high: list[float], low: list[float], conversion: int, base: int, span: int
) -> tuple[Values, Values, Values, Values]:
    """전환선·기준선·선행스팬 1·2(호소다). 선행스팬은 오늘을 첫 봉으로 센 base 번째 봉 자리에 놓는다"""

    def middle(n: int) -> Values:
        return [
            (max(high[i + 1 - n : i + 1]) + min(low[i + 1 - n : i + 1])) / 2 if i + 1 >= n else None
            for i in range(len(high))
        ]

    fast, slow = middle(conversion), middle(base)
    lead: Values = [None] * (base - 1)
    a = [None if f is None or s is None else (f + s) / 2 for f, s in zip(fast, slow, strict=True)]
    return fast, slow, lead + a, lead + middle(span)


def atr(high: list[float], low: list[float], close: list[float], n: int) -> Values:
    """Wilder ATR: TR 은 둘째 봉부터, 첫 ATR 은 TR n 개의 평균, 이후 (avg·(n-1) + TR) / n"""
    out: Values = [None] * len(close)
    if len(close) <= n:
        return out
    tr = [
        max(high[i] - low[i], abs(high[i] - close[i - 1]), abs(low[i] - close[i - 1]))
        for i in range(1, len(close))
    ]
    avg = sum(tr[:n]) / n
    out[n] = avg
    for i in range(n + 1, len(close)):
        avg = (avg * (n - 1) + tr[i - 1]) / n
        out[i] = avg
    return out


# ── 지지·저항선(ADR 0009) — 반복문으로 옮긴 정의 ──

Pivot = tuple[int, str, float, int]  # (봉, "high"/"low", 가격, 확정 봉)


def pivots(
    high: list[float], low: list[float], atr_: Values, left: int, right: int, k: float
) -> list[Pivot]:
    out: list[Pivot] = []
    for i in range(left, len(high) - right):
        window = range(i - left, i + right + 1)
        hs, ls = [high[j] for j in window], [low[j] for j in window]
        vol = atr_[i + right]
        if vol is None or any(math.isnan(x) for x in hs + ls):
            continue
        # 같은 최고가가 여럿이면 가장 왼쪽 봉만: 왼쪽은 더 낮아야(<), 오른쪽은 넘지 않아야(<=) 한다
        if (
            all(high[j] < high[i] for j in window if j < i)
            and all(high[j] <= high[i] for j in window if j > i)
            and high[i] - min(ls) >= k * vol
        ):
            out.append((i, "high", high[i], i + right))
        if (
            all(low[j] > low[i] for j in window if j < i)
            and all(low[j] >= low[i] for j in window if j > i)
            and max(hs) - low[i] >= k * vol
        ):
            out.append((i, "low", low[i], i + right))
    return sorted(out)


def lines(
    ps: list[Pivot],
    end: int,
    atr_end: float,
    close_end: float,
    tol: float,
    min_touches: int,
    lookback: int,
    max_lines: int,
) -> list[tuple[float, str, int, int, int, int]]:
    """(가격, 종류, 반응 수, 첫 반응, 마지막 반응, 유효 시작)"""
    recent = sorted(
        (p for p in ps if p[3] <= end and p[0] > end - lookback), key=lambda p: (p[2], p[0])
    )
    groups: list[list[Pivot]] = []
    for p in recent:
        if groups and p[2] - groups[-1][0][2] <= tol * atr_end:
            groups[-1].append(p)
        else:
            groups.append([p])
    found = []
    for g in groups:
        if len(g) < min_touches:
            continue
        price = sum(p[2] for p in g) / len(g)
        kind = "support" if price <= close_end else "resistance"
        found.append(
            (
                price,
                kind,
                len(g),
                min(p[0] for p in g),
                max(p[0] for p in g),
                sorted(p[3] for p in g)[min_touches - 1],
            )
        )
    out = []
    for kind in ("support", "resistance"):
        same = sorted(
            (f for f in found if f[1] == kind), key=lambda f: (abs(f[0] - close_end), f[0])
        )
        out += same[:max_lines]
    return out


# ── 분할매수(ADR 0011) ──


def split_buy(
    supports: list[float],
    atr_end: float,
    close_end: float,
    steps: int,
    gap: float,
    max_gap: float,
    ramp: float,
    stop: float,
) -> tuple[list[tuple[float, float, float, str]], float, float]:
    """[(가격, 비중, 누적 평균단가, 출처)], 손절가, 손실률. 모든 가격이 양수인 입력만 다룬다"""
    prices: list[float] = []
    sources: list[str] = []
    for _ in range(steps):
        base = prices[-1] if prices else close_end
        chosen = None
        for s in sorted(supports, reverse=True):  # 높은 가격부터 = 가까운 순
            if base - max_gap * atr_end <= s <= base - gap * atr_end:
                chosen = s
                break
        sources.append("atr" if chosen is None else "support")
        prices.append(base - gap * atr_end if chosen is None else chosen)
    money = [1000 * (1 + ramp * n) for n in range(steps)]
    out = []
    for n in range(steps):
        quantity = sum(money[i] / prices[i] for i in range(n + 1))
        out.append((prices[n], money[n] / sum(money), sum(money[: n + 1]) / quantity, sources[n]))
    stop_price = prices[-1] - stop * atr_end
    value_at_stop = sum(m / p for m, p in zip(money, prices, strict=True)) * stop_price
    return out, stop_price, (sum(money) - value_at_stop) / sum(money)


# ── 백테스트(ADR 0013) — 1000원으로 묶음마다 따라가며 주식 수와 현금을 센다 ──

Plan = tuple[list[tuple[float, float]], float | None, float]  # [(가격, 비중)], 손절가, ATR
RefTrade = tuple[list[tuple[int, float]], int, float, str, float]


def backtest(
    bars: list[tuple[float, float, float, float]],
    plan: Callable[[int], Plan | None],
    start: int,
    take: float,
    max_hold: int,
    cost: float,
) -> tuple[list[RefTrade], float]:
    """([(체결 [(봉, 가격)], 끝 봉, 매도가, 이유, 수익률)], 마지막 금액 / 처음 금액). 마지막까지 못 판 묶음의 이유는 open.
    모든 가격이 양수인 입력만 다룬다"""
    wealth, trades, day = 1000.0, [], start
    while day < len(bars):
        order = plan(day - 1)
        if order is None or bars[day][2] > order[0][0][0]:
            day += 1
            continue
        steps, stop, atr_ = order
        budget, cash, shares = wealth, wealth, 0.0
        spent = units = 0.0  # 비용을 뺀 평균단가용
        fills: list[tuple[int, float]] = []
        first, sold = day, None
        while sold is None:
            o, h, low, c = bars[day]
            goal = spent / units + take * atr_ if units else math.inf
            if o >= goal:
                sold = (o, "take")
                break
            new = [(min(o, p), w) for p, w in steps[len(fills) :] if low <= p]
            for price, w in new:
                money = budget * w
                cash -= money
                shares += money / price / (1 + cost)
                spent += money
                units += money / price
                fills.append((day, price))
            if stop is not None and low <= stop:
                sold = (min(o, stop), "stop")
            elif not new and h >= goal:
                sold = (goal, "take")
            elif day - first == max_hold - 1:
                sold = (c, "time")
            elif day == len(bars) - 1:
                sold = (c, "open")
            else:
                day += 1
        wealth = cash + shares * sold[0] * (1 - cost)
        trades.append((fills, day, sold[0], sold[1], wealth / budget - 1))
        day += 1
    return trades, wealth / 1000


# ── 매매 방식 백테스트(ADR 0024) — 봉마다 "언제 샀나"를 먼저 가르고, 그 뒤에 일어날 수 있는 일만 본다 ──


def trade_backtest(
    bars: list[tuple[float, float, float, float]],
    plan: Callable[[int], list[float]],
    order: str,
    start: int,
    max_hold: int,
    cost: float,
) -> tuple[list[tuple[int, float, int, float, str, float]], int]:
    """([(산 봉, 산 가격, 끝 봉, 판 가격, 이유, 수익률)], 순서를 모르는 봉 수). plan(t) 는 봉 t 에 낼
    [매수가, 손절가, 목표가]. order: limit 내려오면, stop 넘으면, open 시가에. 가격이 모두 양수인 입력만 다룬다"""
    trades, unsure, day = [], 0, start
    while day < len(bars):
        o, h, low, c = bars[day]
        prices = plan(day)
        if len(prices) < 3:
            day += 1
            continue
        entry, stop, goal = prices
        at_open = order == "open" or (o <= entry if order == "limit" else o >= entry)
        if not at_open and not (low <= entry if order == "limit" else h >= entry):
            day += 1
            continue
        if order == "stop" and o >= goal:
            day += 1
            continue
        paid, first, sold = o if at_open else entry, day, None
        # 산 날
        if order == "limit":
            if low <= stop:
                sold = (min(o, stop), "stop")
                unsure += h >= goal and o > stop
            else:
                unsure += h >= goal
        elif low <= stop:
            sold = (stop, "stop")
            unsure += h >= goal or (not at_open and c > stop)
        elif h >= goal:
            sold = (goal, "take")
        # 다음 날부터
        while sold is None and day + 1 < len(bars):
            day += 1
            o, h, low, c = bars[day]
            if o >= goal or o <= stop:
                sold = (o, "take" if o >= goal else "stop")
            elif low <= stop:
                sold = (stop, "stop")
                unsure += h >= goal
            elif h >= goal:
                sold = (goal, "take")
            elif day - first + 1 == max_hold:
                sold = (c, "time")
        price, reason = sold or (c, "open")
        rate = price * (1 - cost) / (paid * (1 + cost)) - 1
        trades.append((first, paid, day, price, reason, rate))
        day += 1
    return trades, unsure


# ── 피보나치 되돌림(ADR 0015) ──


def fibonacci(
    high: list[float], low: list[float], close: list[float], end: int, lookback: int
) -> list[tuple[float, float, int, int, bool]]:
    """end 봉까지만 보고 뒤에서부터 훑는다. (비율, 가격, 시작 봉, 도착 봉, 잘린 구간)"""
    if end + 1 < lookback:
        return []
    first = end - lookback + 1
    top = bottom = end
    for i in range(end - 1, first - 1, -1):  # 더 높을(낮을) 때만 바꾸므로 같은 값이면 최근 봉이다
        if high[i] > high[top]:
            top = i
        if low[i] < low[bottom]:
            bottom = i
    width = high[top] - low[bottom]
    if top == bottom or low[bottom] <= 0 or width < close[end] / 100:
        return []
    ratios = (0, 0.236, 0.382, 0.5, 0.618, 0.786, 1)
    if bottom < top:  # 상승: 고점에서 내려온다
        return [(r, high[top] - width * r, bottom, top, bottom == first) for r in ratios]
    return [(r, low[bottom] + width * r, top, bottom, top == first) for r in ratios]


# ── 피벗 포인트(ADR 0016) ──


def pivot_points(
    days: list[date],
    high: list[float],
    low: list[float],
    close: list[float],
    end: int,
    unit: str,
) -> tuple[list[float], int, int, int] | None:
    """end 봉까지만 보고 하루씩 훑는다. (R2·R1·P·S1·S2, 첫 봉, 마지막 봉, 알게 된 봉). 낼 기간이 없으면 None"""

    def period(d: date) -> tuple[int, int]:
        return d.isocalendar()[:2] if unit == "week" else (d.year, d.month)

    def finished_on(i: int) -> bool:
        d = days[i] + timedelta(days=1)
        while d.isoweekday() > 5:
            d += timedelta(days=1)
        return period(d) != period(days[i])

    last = end
    if not finished_on(end):
        while last >= 0 and period(days[last]) == period(days[end]):
            last -= 1
    if last < 0:
        return None
    start = last
    while start >= 0 and period(days[start]) == period(days[last]):
        start -= 1
    if start < 0:
        return None
    start += 1
    h, lo = max(high[start : last + 1]), min(low[start : last + 1])
    p = (h + lo + close[last]) / 3
    prices = [p + h - lo, p + (p - lo), p, p - (h - p), p - h + lo]
    return prices, start, last, last if finished_on(last) else last + 1


# ── 매물대(ADR 0017) ──


def volume_profile(
    high: list[float],
    low: list[float],
    volume: list[float],
    end: int,
    lookback: int,
) -> tuple[float, float, float, float, list[float]] | None:
    """end 봉까지만 보고 적힌 소수(10.1)를 그대로 분수로 바꿔 정확히 계산한다. (VAH, POC, VAL, 구간 비율, 칸별 비율)"""
    first = end - lookback + 1
    if first < 0:
        return None
    h, lo, v = (
        [Fraction(str(float(x))) for x in xs[first : end + 1]] for xs in (high, low, volume)
    )
    bottom, width = min(lo), (max(h) - min(lo)) / 50
    bins = [Fraction(0)] * 50
    for bar_high, bar_low, bar_volume in zip(h, lo, v, strict=True):
        for k in range(50):
            edge = bottom + k * width
            if bar_high == bar_low:
                inside = edge <= bar_low < edge + width or (k == 49 and bar_low == edge + width)
                bins[k] += bar_volume if inside else 0
            else:
                covered = min(bar_high, edge + width) - max(bar_low, edge)
                bins[k] += max(covered, Fraction(0)) / (bar_high - bar_low) * bar_volume
    poc = bins.index(max(bins))
    chosen = [poc]
    while sum(bins[k] for k in chosen) < Fraction(7, 10) * sum(bins):
        neighbors = [k for k in (chosen[0] - 1, chosen[-1] + 1) if 0 <= k < 50]
        chosen = sorted([*chosen, max(neighbors, key=lambda k: bins[k])])  # 같으면 앞(아래)
    return (
        float(bottom + (chosen[-1] + 1) * width),
        float(bottom + (poc + Fraction(1, 2)) * width),
        float(bottom + chosen[0] * width),
        float(sum(bins[k] for k in chosen) / sum(bins)),
        [float(x / sum(bins)) for x in bins],
    )


# ── 눌림목 매수(ADR 0021) ──


def pullback(
    high: list[float],
    low: list[float],
    close: list[float],
    end: int,
    *,
    fast: int = 20,
    slow: int = 60,
    slope: int = 20,
    stop: float = 1.5,
    reward: float = 2.0,
) -> tuple[int, list[float]] | None:
    """end 봉까지만 본다. (근거 이동평균의 기간, [매수가, 손절가, 목표가]). 상승 추세가 아니면 None"""
    if fast >= slow or end + 1 < slow + slope:
        return None
    if any(low[i] <= 0 for i in range(end - slow - slope + 1, end + 1)):
        return None

    def mean(last: int, n: int) -> float:
        return sum(close[last - n + 1 : last + 1]) / n

    now, short, long, before = close[end], mean(end, fast), mean(end, slow), mean(end - slope, slow)
    same = now / 1_000_000
    if now - long <= same or short - long <= same or long - before <= same:
        return None
    vol = atr(high[: end + 1], low[: end + 1], close[: end + 1], 14)[end]
    if vol is None or vol < now * 0.0005:
        return None
    period, price = (slow, long) if short > now + same else (fast, short)
    cut = price - stop * vol
    return period, [price, cut, price + reward * (price - cut)] if cut > now / 1e6 else [price]


# ── 돌파 매수(ADR 0022) ──


def breakout(
    high: list[float],
    low: list[float],
    close: list[float],
    end: int,
    *,
    lookback: int = 20,
    stop: float = 1.5,
    reward: float = 2.0,
) -> list[float]:
    """end 봉까지만 본다. [매수가, 손절가, 목표가]. 값을 낼 수 없으면 빈 목록"""
    if end + 1 < lookback:
        return []
    price = close[end]
    for i in range(end, end - lookback, -1):
        if low[i] <= 0:
            return []
        if high[i] > price:
            price = high[i]
    vol = atr(high[: end + 1], low[: end + 1], close[: end + 1], 14)[end]
    if vol is None or vol < close[end] * 0.0005:
        return []
    cut = price - stop * vol
    return [price, cut, price + reward * (price - cut)] if cut > close[end] / 1e6 else [price]


# ── 과매도 반등 매수(ADR 0023) ──


def oversold(
    high: list[float],
    low: list[float],
    close: list[float],
    end: int,
    *,
    period: int = 14,
    level: float = 30,
    stop: float = 1.5,
    reward: float = 2.0,
) -> list[float]:
    """end 봉까지만 본다. [매수가, 손절가, 목표가]. 매수가는 식 대신 이분법으로 찾는다. 과매도가 아니면 빈 목록"""
    if end < period or any(low[i] <= 0 for i in range(end - period, end + 1)):
        return []
    up = down = 0.0
    for i in range(1, end + 1):
        step = close[i] - close[i - 1]
        if i <= period:
            up += max(step, 0) / period
            down += max(-step, 0) / period
        else:
            up = (up * (period - 1) + max(step, 0)) / period
            down = (down * (period - 1) + max(-step, 0)) / period

    def next_rsi(rise: float) -> float:
        gained = up * (period - 1) + rise
        return 100 * gained / (gained + down * (period - 1))

    now = close[end]
    if up + down == 0 or next_rsi(now / 1_000_000) >= level:
        return []
    small, large = 0.0, now * 10
    for _ in range(100):
        middle = (small + large) / 2
        small, large = (middle, large) if next_rsi(middle) < level else (small, middle)
    vol = atr(high[: end + 1], low[: end + 1], close[: end + 1], 14)[end]
    if vol is None or vol < now * 0.0005:
        return []
    price = now + large
    cut = price - stop * vol
    return [price, cut, price + reward * (price - cut)] if cut > now / 1e6 else [price]
