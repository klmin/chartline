import { useQuery } from "@tanstack/react-query";

import { quoteQueries } from "@/lib/api/quotes";
import { sessionText, timeText } from "@/lib/market-overview";

import { ExtendedPrice } from "../extended-price";

/** 지금이 어느 장인지와 시간외 가격. 차트의 봉과 지표에는 넣지 않는다. 장을 구분하지 않거나 받지 못하면 비운다 */
export function SessionPrice({ code }: { code: string }) {
  const { data } = useQuery(quoteQueries.symbols([code]));
  const quote = data?.items[0]?.quote;
  if (!quote?.session) return null;
  return (
    <p className="session">
      {quote.extended ? (
        <>
          <ExtendedPrice code={code} quote={quote} /> <small>정규장 종가 대비</small>
        </>
      ) : (
        <small>
          {sessionText(quote)} · 시세 <time dateTime={quote.at}>{timeText(quote.at)}</time>
        </small>
      )}
    </p>
  );
}
