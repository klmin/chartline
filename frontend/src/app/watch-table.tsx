import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { quoteQueries } from "@/lib/api/quotes";
import { COLUMNS, nextSort, type Sort, sortByStanding } from "@/lib/watch-view";
import type { Watchlist as Items } from "@/lib/watchlist";

import { RateText } from "./rate-text";
import { SymbolName } from "./symbol-name";

const MARKS = { ascending: "▲", descending: "▼" } as const;
const NOTHING: ReadonlyMap<string, null> = new Map();

/** 관심종목이 지금 어디쯤 있는지 한눈에 견주는 표 */
export function WatchTable({ items }: { items: Items }) {
  const codes = items.map(({ code }) => code).toSorted(); // 순서만 바꿨을 때 다시 받지 않는다
  const { data, error } = useQuery(quoteQueries.standings(codes));
  const [sort, setSort] = useState<Sort>();
  const found = data ?? NOTHING;
  return (
    <div className="watch-table">
      {error && !data && <p role="alert">상태를 받지 못했습니다. 5분마다 다시 시도합니다.</p>}
      <table aria-label="관심종목 상태">
        <thead>
          <tr>
            <th scope="col">종목</th>
            {COLUMNS.map(({ key, name }) => {
              const direction = sort?.key === key ? sort.direction : undefined;
              return (
                <th key={key} scope="col" aria-sort={direction ?? "none"}>
                  <button type="button" onClick={() => setSort(nextSort(sort, key))}>
                    {name}
                    {direction && <span aria-hidden="true">{MARKS[direction]}</span>}
                  </button>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sortByStanding(items, sort, found).map(({ code, name }) => {
            const standing = found.get(code);
            return (
              <tr key={code}>
                <th scope="row">
                  <Link href={{ pathname: "/chart", query: { code } }}>
                    <SymbolName code={code} name={name} />
                  </Link>
                </th>
                {COLUMNS.map(({ key }) => (
                  <td key={key}>
                    {key === "rsi" ? (
                      <Rsi value={standing?.rsi ?? null} />
                    ) : (
                      <RateText value={standing?.[key] ?? null} />
                    )}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="muted">
        일봉의 마지막 종가로 계산하고 1시간마다 새로 받습니다. 20일선과 60일선은 그 평균에서, 52주
        고점은 52주의 가장 높은 종가에서 얼마나 떨어졌는지입니다. 배당을 반영하지 않아 차트의 RSI 와
        조금 다를 수 있습니다. 매매 신호가 아닙니다.
      </p>
    </div>
  );
}

/** 30 이하와 70 이상에는 이름을 붙인다 */
function Rsi({ value }: { value: number | null }) {
  if (value === null) return "–";
  const note = value <= 30 ? "과매도" : value >= 70 ? "과매수" : undefined;
  return (
    <>
      {value.toFixed(0)}
      {note && <small>{note}</small>}
    </>
  );
}
