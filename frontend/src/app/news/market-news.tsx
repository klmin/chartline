"use client";

import { useState } from "react";

import type { NewsMarket } from "@/lib/trading-view";

import { InfoTitle } from "../info";
import { TradingView } from "../trading-view";

const MARKETS: Record<NewsMarket, string> = {
  stock: "미국 주식",
  index: "지수",
  forex: "환율",
  crypto: "코인",
};
const KEYS = Object.keys(MARKETS) as NewsMarket[];

export function MarketNews() {
  const [market, setMarket] = useState<NewsMarket>("stock");
  return (
    <section aria-label="뉴스" className="card market-news">
      <InfoTitle title="뉴스 (영어)">
        TradingView 가 고른 기사입니다. 한국어 기사는 제공하지 않습니다. 국내 뉴스는 아래의 네이버
        금융 뉴스에서 봅니다. 종목마다의 뉴스는 미국 종목의 차트 화면에 있습니다.
      </InfoTitle>
      <div role="group" aria-label="뉴스 종류" className="segments">
        {KEYS.map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={key === market}
            onClick={() => setMarket(key)}
          >
            {MARKETS[key]}
          </button>
        ))}
      </div>
      <TradingView
        widget={{ kind: "news", market }}
        title={`${MARKETS[market]} 뉴스`}
        href="https://www.tradingview.com/news/"
      />
    </section>
  );
}
