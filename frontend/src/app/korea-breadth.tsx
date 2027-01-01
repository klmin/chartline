"use client";

import { useQuery } from "@tanstack/react-query";

import { ApiError } from "@/lib/api/client";
import { type KoreaBreadth as Breadth, rankingQueries } from "@/lib/api/ranking";
import { compactText } from "@/lib/day-info";
import { TREND_COLORS } from "@/lib/market-overview";
import { cssColor } from "@/lib/theme";

import { InfoTitle } from "./info";

type Moves = Breadth["markets"][number];

const NAMES: Record<Moves["market"], string> = { KOSPI: "코스피", KOSDAQ: "코스닥" };
const UP = cssColor(TREND_COLORS.up!);
const DOWN = cssColor(TREND_COLORS.down!);

const shareText = ({ advancing, declining, unchanged }: Moves) => {
  const total = advancing + declining + unchanged;
  return total > 0 ? `${((advancing / total) * 100).toFixed(1)}%` : "–";
};

const ROWS: [name: string, meaning: string, value: (moves: Moves) => React.ReactNode][] = [
  [
    "오른 종목 / 내린 종목",
    "전 거래일 종가 대비",
    ({ advancing, declining }) => (
      <>
        <span style={{ color: UP }}>{advancing}</span> /{" "}
        <span style={{ color: DOWN }}>{declining}</span>
      </>
    ),
  ],
  ["오른 종목의 비율", "제자리인 종목까지 넣은 전체에서", shareText],
  ["29% 이상 오른 종목", "상한가이거나 그 가까이", ({ surged }) => `${surged}개`],
  ["29% 이상 내린 종목", "하한가이거나 그 가까이", ({ plunged }) => `${plunged}개`],
  ["거래대금", "하루 동안 거래된 금액", ({ turnover }) => `${compactText(turnover)}원`],
];

/** 국내 시장 폭. 인증키가 없는 서버에서는 자리를 두지 않는다 */
export function KoreaBreadth() {
  const { data, error } = useQuery(rankingQueries.koreaBreadth());
  if (error instanceof ApiError && error.status === 503) return null;
  return (
    <section aria-label="국내 시장 폭" className="card us-market">
      <InfoTitle title="시장 폭 (국내)">
        <p>
          지수는 삼성전자 같은 큰 회사 몇 개만 올라도 오릅니다. 시장 폭은{" "}
          <b>얼마나 많은 종목이 함께 올랐는지</b>를 봅니다.
        </p>
        <p>
          금융위원회가 하루 한 번, 다음 영업일 오후에 내는 시세로 셉니다. 우선주도 한 종목으로 세고,
          거래가 없던 종목은 뺍니다. 상장 첫날인 종목은 공모가와 견주며, 가격 제한이 없는 첫날과
          정리매매 종목도 29% 넘게 움직였으면 함께 셉니다.
        </p>
      </InfoTitle>
      {error && !data && <p role="alert">국내 시장 폭을 불러오지 못했습니다.</p>}
      {!data && !error && <p>불러오는 중…</p>}
      {data && (
        <>
          <table>
            <thead>
              <tr>
                <th scope="col">
                  <span className="visually-hidden">항목</span>
                </th>
                {data.markets.map(({ market }) => (
                  <th key={market} scope="col">
                    {NAMES[market]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ROWS.map(([name, meaning, value]) => (
                <tr key={name}>
                  <th scope="row">
                    {name}
                    <br />
                    <small>{meaning}</small>
                  </th>
                  {data.markets.map((moves) => (
                    <td key={moves.market}>
                      <strong>{value(moves)}</strong>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <p>
            <small>
              {data.as_of} 종가 기준 · 출처 {data.source}
              {(data.stale || error) && " · 새 값을 받지 못해 마지막으로 받은 값입니다"}
            </small>
          </p>
        </>
      )}
      <p>
        <small>참고값이며 매매 신호가 아닙니다.</small>
      </p>
    </section>
  );
}
