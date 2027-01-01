"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";

import { dividendQueries } from "@/lib/api/dividends";
import { earningsQueries } from "@/lib/api/earnings";
import { useQuote } from "@/lib/hooks/use-quote";
import { useToday } from "@/lib/hooks/use-today";
import { sendVisit } from "@/lib/visits";

import { Dividends } from "../../chart/dividends";
import { SymbolFeeds } from "../../chart/symbol-feeds";
import { SymbolInfo } from "../../chart/symbol-info";
import { QuoteCard } from "../../quote-card";

type Props = { code: string; name: string; etf: boolean };

/**
 * 연 뒤에 받는 값. 오늘을 모르는 정적 HTML 에서는 자리만 잡는다. 배당까지 받기 전에는 아래 칸이 화면에 들어왔다가
 * 밀리지 않게 한 화면을 비워 둔다. 로봇에게는 시세가 막혀 있어, 받지 못했다는 글이 검색 결과에 나오지 않게 한다
 */
export function StockNow(props: Props) {
  const { code } = props;
  const today = useToday();
  useEffect(() => sendVisit("/stocks/[slug]", code), [code]);
  const { isPending } = useQuery({
    ...dividendQueries.paid(code, today ?? ""),
    enabled: today !== null,
  });
  return (
    <div className="stock-now" data-loading={isPending} data-nosnippet="">
      {today && <Now {...props} today={today} />}
      {isPending && (
        <p role="status" className="muted">
          불러오는 중…
        </p>
      )}
    </div>
  );
}

function Now({ code, name, etf, today }: Props & { today: string }) {
  const { item } = useQuote(code, true);
  const earnings = useQuery({ ...earningsQueries.dates(code), enabled: !etf });
  return (
    <>
      <section aria-label="현재 시세" className="stock-quote">
        <QuoteCard
          code={code}
          name={name}
          unit={item?.unit ?? "price"}
          quote={item?.quote ?? null}
        />
      </section>
      {!etf && (
        <SymbolInfo
          code={code}
          to={today}
          next={earnings.data?.next}
          earningsFailed={earnings.isError}
        />
      )}
      <Dividends code={code} to={today} />
      {!etf && <SymbolFeeds code={code} />}
    </>
  );
}
