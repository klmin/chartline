"use client";

import { useQuery } from "@tanstack/react-query";

import { usMarketQueries } from "@/lib/api/us-market";
import { timeText } from "@/lib/market-overview";

import { RateText } from "./rate-text";

/** S&P 500 업종지수의 오늘 등락(ADR 0039) */
export function SectorIndexes() {
  const { data, error, errorUpdateCount } = useQuery(usMarketQueries.sectors());
  const failed = error !== null || (!data && errorUpdateCount > 0);
  return (
    <section aria-label="미국 업종지수" className="card us-market">
      <h2>미국 업종지수 (S&P 500)</h2>
      {failed && (
        <p role="alert">
          업종지수를 {data ? "새로 " : ""}받지 못했습니다. 1분마다 다시 시도합니다.
          {data && " 아래는 마지막으로 받은 값입니다."}
        </p>
      )}
      {!data && !failed && <p>불러오는 중…</p>}
      {data && (
        <>
          <ul className="tiles">
            {data.items.map((item) => (
              <li key={item.name}>
                {item.name}{" "}
                <strong>
                  <RateText value={item.change_rate} />
                </strong>
              </li>
            ))}
          </ul>
          <p>
            <small>
              S&P 500 의 회사를 업종별로 묶은 <b>지수</b>입니다. ETF 가 아니라 사고팔 수 없습니다.
              전 거래일 종가 대비이고 많이 오른 순입니다
              {data.quoted_at && ` (${timeText(data.quoted_at)} 값)`}. 야후의 비공식 시세라 늦거나
              틀릴 수 있습니다.
            </small>
          </p>
        </>
      )}
    </section>
  );
}
