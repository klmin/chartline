"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { earningsQueries } from "@/lib/api/earnings";
import { dayText, daysLeftText, upcomingEarnings } from "@/lib/earnings";
import { useWatchlist } from "@/lib/hooks/use-watchlist";
import { countryOf } from "@/lib/symbol-name";
import type { Watchlist } from "@/lib/watchlist";

import { InfoTitle } from "./info";
import { SymbolName } from "./symbol-name";

const SHOWN = 5; // 먼저 보이는 수

/** 관심종목의 다음 실적 발표일. 상장 종목이 하나도 없으면(지수·코인뿐) 그리지 않는다 */
export function EarningsSchedule() {
  const { items } = useWatchlist();
  const listed = items?.filter(({ code }) => countryOf(code) !== undefined) ?? [];
  return listed.length > 0 ? <Schedule items={listed} /> : null;
}

function Schedule({ items }: { items: Watchlist }) {
  const codes = items.map(({ code }) => code).toSorted(); // 순서만 바꿨을 때 다시 받지 않는다
  const [all, setAll] = useState(false);
  const { data, isError, isPlaceholderData } = useQuery({
    ...earningsQueries.schedule(codes),
    placeholderData: (previous) => previous, // 종목을 넣고 빼는 동안 나머지를 그대로 둔다
  });
  const upcoming = data ? upcomingEarnings(items, data) : [];
  const failed = data?.items.filter(({ failed }) => failed).length ?? 0;
  const loading = (!data || isPlaceholderData) && !isError;
  return (
    <section aria-label="실적 발표 일정" className="card schedule">
      <InfoTitle title="실적 발표 일정">
        날짜는 거래소 현지 기준입니다. &quot;예상&quot;은 회사가 확정하지 않은 날이라 바뀔 수
        있습니다. 국내 종목의 잠정 실적은 들어 있지 않습니다.
        {data && ` 출처 ${data.source}`}
      </InfoTitle>
      {upcoming.length > 0 && (
        <ul>
          {(all ? upcoming : upcoming.slice(0, SHOWN)).map(({ code, name, next }) => (
            <li key={code}>
              <Link href={{ pathname: "/chart", query: { code } }}>
                <SymbolName code={code} name={name} />
                <span>
                  {dayText(next.date)}
                  {next.estimated && " 예상"}
                  <small>{daysLeftText(next.days_left)}</small>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {upcoming.length > SHOWN && (
        <button type="button" aria-expanded={all} onClick={() => setAll((on) => !on)}>
          {all ? "가까운 것만 보기" : `${upcoming.length - SHOWN}개 더 보기`}
        </button>
      )}
      {loading && (
        <p role="status">관심종목의 발표일을 받는 중… 종목이 많으면 10초 넘게 걸립니다.</p>
      )}
      {data && !loading && !isError && upcoming.length === 0 && failed === 0 && (
        <p>예정된 실적 발표가 없습니다.</p>
      )}
      {isError ? (
        <p role="status">실적 발표일을 받지 못했습니다. 5분 뒤 다시 시도합니다.</p>
      ) : (
        failed > 0 && (
          <p role="status">{failed}종목의 발표일을 받지 못했습니다. 잠시 뒤 다시 시도합니다.</p>
        )
      )}
    </section>
  );
}
