"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { feedQueries } from "@/lib/api/feeds";
import { dayText } from "@/lib/earnings";
import { holdings } from "@/lib/holdings";
import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { useWatchlist } from "@/lib/hooks/use-watchlist";
import { countryOf } from "@/lib/symbol-name";
import { WATCHLIST_MAX } from "@/lib/watchlist";

import { InfoTitle } from "./info";

const SHOWN = 5; // 먼저 보이는 수

/** 관심종목과 보유 종목이 최근에 낸 공시. 국내 종목이 없거나 서버에 키가 없으면 그리지 않는다 */
export function RecentFilings() {
  const { items: watched } = useWatchlist();
  const { value: held } = useStoredValue(holdings);
  const { data: info } = useQuery(feedQueries.info);
  const names = new Map(
    [...(watched ?? []), ...(held ?? [])]
      .filter(({ code }) => countryOf(code) === "KR")
      .map(({ code, name }) => [code, name]),
  );
  return info?.filings && names.size > 0 ? <List names={names} /> : null;
}

function List({ names }: { names: ReadonlyMap<string, string> }) {
  const codes = [...names.keys()].slice(0, WATCHLIST_MAX).toSorted(); // 관심종목이 먼저다
  const [all, setAll] = useState(false);
  const { data, isError, isPlaceholderData } = useQuery({
    ...feedQueries.recentFilings(codes),
    placeholderData: (previous) => previous,
  });
  const items = data?.items.filter(({ code }) => names.has(code)) ?? []; // 방금 뺀 종목
  const loading = (!data || isPlaceholderData) && !isError;
  return (
    <section aria-label="최근 공시" className="card schedule">
      <InfoTitle title="최근 공시">
        관심종목과 보유 종목 가운데 국내 종목이 최근 7일 동안 낸 공시입니다. 임원과 주요 주주의 지분
        보고는 한 줄로 묶었고, 누르면 마지막에 낸 원문이 열립니다.
        {names.size > WATCHLIST_MAX && ` ${WATCHLIST_MAX}종목까지 보며 관심종목이 먼저입니다.`}
        {data && ` 출처 ${data.source}`}
      </InfoTitle>
      {items.length > 0 && (
        <ul>
          {(all ? items : items.slice(0, SHOWN)).map(({ code, filing, count }) => (
            <li key={`${code} ${filing.url}`}>
              <a href={filing.url} target="_blank" rel="noreferrer">
                <span>
                  {filing.title}
                  {count > 1 && ` 외 ${count - 1}건`}
                  <small>{names.get(code)}</small>
                </span>
                <span>{dayText(filing.day)}</span>
              </a>
            </li>
          ))}
        </ul>
      )}
      {items.length > SHOWN && (
        <button type="button" aria-expanded={all} onClick={() => setAll((on) => !on)}>
          {all ? "최근 것만 보기" : `${items.length - SHOWN}개 더 보기`}
        </button>
      )}
      {loading && <p role="status">공시를 받는 중…</p>}
      {data && !loading && !isError && items.length === 0 && data.failed === 0 && (
        <p>최근 {data.days}일 동안 낸 공시가 없습니다.</p>
      )}
      {isError ? (
        <p role="status">공시를 받지 못했습니다. 잠시 뒤 다시 시도합니다.</p>
      ) : (
        data &&
        !loading &&
        data.failed > 0 && <p role="status">{data.failed}종목의 공시를 받지 못했습니다.</p>
      )}
    </section>
  );
}
