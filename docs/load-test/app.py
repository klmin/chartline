"""부하 시험용 앱. 시험하는 요청이 야후에 닿는 두 곳만 가짜로 바꾸고 나머지는 공개 서버와 같다."""

import time
import zlib

import numpy as np
import pandas as pd
import yfinance as yf

from app.market.yahoo_search import YahooSearchSource
from app.public import create_public_app

SLOW = "TSLA"  # 배포 중에 오래 걸리는 요청이 끊기는지 보는 종목


def history(self, start, end, **_):
    time.sleep(6 if self.ticker == SLOW else 0.3)
    print(f"UPSTREAM {self.ticker}", flush=True)
    first = max(pd.Timestamp(start), pd.Timestamp("2016-01-01"))
    last = pd.Timestamp(end) - pd.Timedelta(days=1)
    days = pd.bdate_range(first, last, tz="America/New_York")
    rng = np.random.default_rng(zlib.crc32(self.ticker.encode()))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.015, len(days))))
    return pd.DataFrame(
        {
            "Open": close * 0.998,
            "High": close * 1.01,
            "Low": close * 0.99,
            "Close": close,
            "Adj Close": close,
            "Volume": rng.integers(1_000_000, 9_000_000, len(days)).astype(float),
            "Dividends": 0.0,
            "Stock Splits": 0.0,
        },
        index=days,
    )


async def search(self, *_, **__):
    return []


yf.Ticker.history = history
YahooSearchSource.search = search
create = create_public_app
