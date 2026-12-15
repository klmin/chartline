"""TA-Lib 네이티브 라이브러리가 이 환경(로컬·CI)에 설치되는지 확인한다(ADR 0004)."""

import numpy as np
import talib


def test_talib_sma_runs() -> None:
    result = talib.SMA(np.array([1.0, 2.0, 3.0, 4.0, 5.0]), timeperiod=3)

    assert np.isnan(result[:2]).all()
    assert result[2:].tolist() == [2.0, 3.0, 4.0]
