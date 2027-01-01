import pytest

from app.analysis.standing import Standing, standing


def test_distances_from_averages() -> None:
    found = standing([*[100.0] * 58, 200.0, 110.0])
    assert found.from_ma20 == pytest.approx(110 / (2110 / 20) - 1)
    assert found.from_ma60 == pytest.approx(110 / (6110 / 60) - 1)


def test_rsi_of_only_rises_and_of_no_change() -> None:
    assert standing([100.0 + i for i in range(15)]).rsi == pytest.approx(100)
    assert standing([100.0] * 30).rsi is None


@pytest.mark.parametrize("count", [0, 1, 14])
def test_too_few_bars(count: int) -> None:
    assert standing([100.0] * count) == Standing(rsi=None, from_ma20=None, from_ma60=None)
