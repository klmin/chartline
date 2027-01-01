"""최근 12개월의 실적과 값어치 비율(ADR 0054). 모르는 값은 None 이다."""

from dataclasses import dataclass


def trailing(year: float | None, now: float | None, year_ago: float | None) -> float | None:
    """지난 한 해에서 1년 전 같은 기간을 빼고 올해 지금까지를 더한다"""
    if year is None or now is None or year_ago is None:
        return None
    return year - year_ago + now


def growth(now: float | None, before: float | None) -> float | None:
    """0.1 = 10%. 적자에서 벌어들인 것은 비율로 말할 수 없다"""
    return now / before - 1 if now is not None and before and before > 0 else None


@dataclass(frozen=True)
class Ratios:
    per: float | None
    pbr: float | None
    roe: float | None  # 0.1 = 10%
    debt: float | None  # 1 = 100%


def ratios(
    *,
    cap: float | None,
    net: float | None,
    equity: float | None,
    total_equity: float | None,
    liabilities: float | None,
) -> Ratios:
    """cap 은 우선주까지 더한 회사의 시가총액, net 과 equity 는 지배주주의 몫이다.

    적자의 PER 과 자본이 모두 깎인 회사의 나머지 비율은 뜻이 없어 비운다"""
    owned = equity if equity and equity > 0 else None
    total = total_equity if total_equity and total_equity > 0 else None
    return Ratios(
        per=cap / net if cap and net and net > 0 else None,
        pbr=cap / owned if cap and owned else None,
        roe=net / owned if net is not None and owned else None,
        debt=liabilities / total if liabilities is not None and total else None,
    )
