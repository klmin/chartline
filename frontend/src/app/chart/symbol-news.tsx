import { useState } from "react";

import { newsSymbol } from "@/lib/trading-view";

import { TradingView } from "../trading-view";

/** 미국 종목의 영어 뉴스. 펼칠 때만 TradingView 를 부른다(ADR 0048) */
export function SymbolNews({ code }: { code: string }) {
  const [open, setOpen] = useState(false);
  const symbol = newsSymbol(code);
  if (!symbol) return null;
  return (
    <section aria-label="뉴스" className="card symbol-news">
      <details onToggle={(event) => setOpen(event.currentTarget.open)}>
        <summary>뉴스 (영어)</summary>
        {open && (
          <>
            <p className="muted">
              TradingView 가 고른 기사입니다. ETF 와 작은 회사는 기사가 없을 수 있습니다.
            </p>
            <TradingView
              widget={{ kind: "news", symbol }}
              title={`${symbol} 뉴스`}
              href="https://www.tradingview.com/news/"
            />
          </>
        )}
      </details>
    </section>
  );
}
