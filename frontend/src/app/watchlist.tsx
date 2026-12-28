"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { quoteQueries } from "@/lib/api/quotes";
import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { useTrends } from "@/lib/hooks/use-trends";
import { useWatchlist } from "@/lib/hooks/use-watchlist";
import { myPrices, nearestText, NO_PRICES } from "@/lib/my-prices";
import { pricePrecision } from "@/lib/price-lines";
import { removeFrom, type Watchlist as Items, watchlist } from "@/lib/watchlist";

import { QuoteCard } from "./quote-card";

export function Watchlist() {
  const { items, saved } = useWatchlist();
  return (
    <section aria-label="관심종목" className="card overview">
      <h2>관심종목</h2>
      {items?.length === 0 && (
        <p>종목을 검색해 차트를 열고 &quot;관심종목 추가&quot;를 누르면 여기에 모입니다.</p>
      )}
      {items && items.length > 0 && <Cards items={items} />}
      {!saved && <p role="status">브라우저에 저장하지 못했습니다. 이 탭에서만 유지됩니다.</p>}
      <p>
        <small>
          지금 쓰는 브라우저나 앱에만 저장됩니다. 다른 PC 나 브라우저에는 보이지 않고, 인터넷 사용
          기록을 지우면 사라질 수 있습니다.
        </small>
      </p>
    </section>
  );
}

function Cards({ items }: { items: Items }) {
  const { data, error, errorUpdateCount } = useQuery(
    quoteQueries.symbols(items.map((item) => item.code)),
  );
  const { value: prices } = useStoredValue(myPrices);
  const note = (code: string) => {
    const price = quotes.get(code)?.quote?.price;
    if (price === undefined) return undefined;
    return nearestText(prices?.[code] ?? NO_PRICES, price, pricePrecision(code, price));
  };
  const trends = useTrends(items.map((item) => item.code));
  // 종목을 넣고 빼면 새 요청이라 data 가 빈다. 받을 때까지, 실패해도 나머지 시세를 그대로 둔다
  const [last, setLast] = useState(data);
  if (data && data !== last) setLast(data);
  const shown = data ?? last;
  // 데이터 없이 다시 시도하는 동안에도 안내를 유지한다(market-overview.tsx 와 같다)
  const failed = error !== null || (!data && errorUpdateCount > 0);
  const quotes = new Map(shown?.items.map((item) => [item.code, item]));
  return (
    <>
      {failed && (
        <p role="alert">
          시세를 {shown ? "새로 " : ""}받지 못했습니다. 1분마다 다시 시도합니다.
          {shown && " 아래는 마지막으로 받은 값입니다."}
        </p>
      )}
      <ul aria-label="관심종목">
        {items.map(({ code, name }) => (
          <li key={code}>
            <QuoteCard
              code={code}
              name={name}
              unit={quotes.get(code)?.unit ?? "price"}
              quote={quotes.get(code)?.quote ?? null}
              trend={trends?.get(code)}
              note={note(code)}
            />
            <button
              type="button"
              aria-label={`${name} 빼기`}
              onClick={() => watchlist.update((list) => removeFrom(list, code))}
            >
              ×
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}
