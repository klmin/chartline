"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { overviewQueries } from "@/lib/api/overview";
import {
  changeText,
  type OverviewItem,
  priceText,
  timeText,
  TREND_COLORS,
} from "@/lib/market-overview";

export function MarketOverview() {
  const { data, error, errorUpdateCount } = useQuery(overviewQueries.market());
  // 데이터 없이 다시 시도하는 동안에는 error 가 비워진다 — 안내가 깜빡이지 않게 실패한 적이 있으면 유지한다
  const failed = error !== null || (!data && errorUpdateCount > 0);
  return (
    <section aria-label="글로벌 시황" className="overview">
      <h2>글로벌 시황</h2>
      {failed && (
        <p role="alert">
          시황을 {data ? "새로 " : ""}받지 못했습니다. 1분마다 다시 시도합니다.
          {data && " 아래는 마지막으로 받은 값입니다."}
        </p>
      )}
      {!data && !failed && <p>불러오는 중…</p>}
      {data?.groups.map((group) => (
        <div key={group.name}>
          <h3>{group.name}</h3>
          <ul aria-label={group.name}>
            {group.items.map((item) => (
              <li key={item.code}>
                <Item item={item} />
              </li>
            ))}
          </ul>
        </div>
      ))}
      <p>
        <small>
          야후의 비공식 시세라 늦거나 틀릴 수 있습니다. 등락은 전 거래일 종가 대비이고, 시각은 그
          값이 나온 때입니다.
        </small>
      </p>
    </section>
  );
}

function Item({ item: { code, name, unit, quote } }: { item: OverviewItem }) {
  const change = quote && changeText(unit, quote);
  return (
    <Link href={{ pathname: "/chart", query: { code } }}>
      <span>{name}</span>
      <strong>{quote ? priceText(unit, quote) : "–"}</strong>
      <span style={{ color: change ? TREND_COLORS[change.trend] : undefined }}>
        {change?.text ?? "–"}
      </span>
      {quote && (
        <small>
          <time dateTime={quote.at}>{timeText(quote.at)}</time>
        </small>
      )}
    </Link>
  );
}
