import pytest

from app.market.matching import normalize, score


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("005930", 100),  # 코드 일치(접미사 없이)
        ("005930.ks", 100),
        ("0059", 80),  # 코드 앞부분
        ("삼성전자", 70),  # 이름 일치
        ("삼성", 60),  # 이름 앞부분
        ("전자", 40),  # 이름 포함
        ("lg", 0),
    ],
)
def test_score(query: str, expected: int) -> None:
    assert score(normalize(query), "005930.KS", ("삼성전자",)) == expected


def test_normalize_ignores_spaces_and_case() -> None:
    assert normalize(" Samsung  Elec ") == "samsungelec"
