import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { quoteQueries, type WatchStanding } from "@/lib/api/quotes";
import { groupOf, type WatchGroup } from "@/lib/watch-group";
import { tickerText } from "@/lib/symbol-name";
import { COLUMNS, lateDays, nextSort, type Sort, sortByStanding } from "@/lib/watch-view";
import type { Watchlist as Items } from "@/lib/watchlist";

import { RateText } from "./rate-text";
import { SymbolName } from "./symbol-name";

const MARKS = { ascending: "▲", descending: "▼" } as const;
const NOTHING: ReadonlyMap<string, WatchStanding> = new Map();

/** 관심종목이 지금 어디쯤 있는지 한눈에 견주는 표 */
export function WatchTable({ items, group }: { items: Items; group: WatchGroup }) {
  const codes = items.map(({ code }) => code).toSorted(); // 순서나 묶음만 바꿨을 때 다시 받지 않는다
  const { data, error, errorUpdateCount } = useQuery(quoteQueries.standings(codes));
  const [sort, setSort] = useState<Sort>();
  // 종목을 넣고 빼면 새 요청이라 data 가 빈다. 받을 때까지, 실패해도 나머지를 그대로 둔다
  const [last, setLast] = useState(data);
  if (data && data !== last) setLast(data);
  const found = data ?? last ?? NOTHING;
  const visible = items.filter(({ code }) => group === "all" || groupOf(code) === group);
  // 데이터 없이 다시 시도하는 동안에도 안내를 유지한다(market-overview.tsx 와 같다)
  const failed =
    error !== null ||
    (!data && errorUpdateCount > 0) ||
    visible.some(({ code }) => found.get(code)?.failed);
  const late = lateDays(found.values());
  return (
    <div className="watch-table">
      {failed && (
        <p role="alert">
          새로 받지 못한 종목이 있습니다. 5분마다 다시 시도합니다. 값이 보이면 마지막으로 받은
          것입니다.
        </p>
      )}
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
          {sortByStanding(visible, sort, found).map(({ code, name }) => {
            const standing = found.get(code)?.standing;
            const day = late.get(code);
            return (
              <tr key={code}>
                <th scope="row">
                  <Link href={{ pathname: "/chart", query: { code } }}>
                    <SymbolName
                      code={code}
                      name={name}
                      note={[tickerText(code), day && `${day} 기준`].filter(Boolean).join(" · ")}
                    />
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
        일봉의 종가로 계산하고, 장중에는 그때까지의 값을 씁니다. 두 시간까지 늦을 수 있습니다.
        20일선과 60일선은 그 평균에서, 52주 고점은 52주의 가장 높은 종가에서 얼마나
        떨어졌는지입니다. 배당과 장중 고가를 반영하지 않아 차트의 값과 조금 다릅니다. 매매 신호가
        아닙니다.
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
      {value.toFixed(1)}
      {note && <small>{note}</small>}
    </>
  );
}
