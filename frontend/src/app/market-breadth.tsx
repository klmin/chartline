"use client";

import { useQuery } from "@tanstack/react-query";

import { type BreadthReport, usMarketQueries } from "@/lib/api/us-market";

import { InfoTitle } from "./info";

type Breadth = NonNullable<BreadthReport["breadth"]>;

const percentText = ({ count, total }: Breadth["above_20"]) =>
  total > 0 ? `${((count / total) * 100).toFixed(1)}%` : "–";

const countText = ({ count, total }: Breadth["above_20"]) => (total > 0 ? `${count}개` : "–");

const rowsOf = (b: Breadth) =>
  [
    ["오른 종목 / 내린 종목", "전 거래일 종가 대비", `${b.advancing} / ${b.declining}`],
    ["20일선 위", "최근 한 달쯤의 평균보다 비싼 종목", percentText(b.above_20)],
    ["50일선 위", "최근 두세 달의 평균보다 비싼 종목", percentText(b.above_50)],
    ["200일선 위", "최근 열 달쯤의 평균보다 비싼 종목", percentText(b.above_200)],
    ["52주 신고가", "종가가 1년 사이 가장 높은 종목", countText(b.new_high)],
    ["52주 신저가", "종가가 1년 사이 가장 낮은 종목", countText(b.new_low)],
    ["RSI 70 이상", "짧은 기간에 많이 오른 종목", percentText(b.overbought)],
    ["RSI 30 이하", "짧은 기간에 많이 내린 종목", percentText(b.oversold)],
  ] as const;

/** S&P 500 의 시장 폭(ADR 0039) */
export function MarketBreadth() {
  const { data, error, errorUpdateCount } = useQuery(usMarketQueries.breadth());
  const failed = error !== null || (!data && errorUpdateCount > 0) || data?.failed;
  const breadth = data?.breadth;
  return (
    <section aria-label="시장 폭" className="card us-market">
      <InfoTitle title="시장 폭 (S&P 500)">
        <p>
          지수는 큰 회사 몇 개만 올라도 오릅니다. 시장 폭은 <b>얼마나 많은 종목이 함께 오르는지</b>
          를 봅니다.
        </p>
        <p>
          야후의 비공식 시세로 하루 한 번 직접 계산합니다. 배당은 넣지 않은 가격이고, 상장한 지 얼마
          안 된 종목은 긴 기간의 값에서 뺍니다.
        </p>
      </InfoTitle>
      {failed && (
        <p role="alert">
          시장 폭을 {breadth ? "새로 " : ""}계산하지 못했습니다. 나중에 다시 시도합니다.
          {breadth && ` 아래는 ${breadth.as_of} 의 값입니다.`}
        </p>
      )}
      {!breadth && !failed && (
        <p>{data ? "계산하고 있습니다. 서버를 새로 켜면 몇 분 걸립니다." : "불러오는 중…"}</p>
      )}
      {breadth && (
        <>
          <table>
            <tbody>
              {rowsOf(breadth).map(([name, meaning, value]) => (
                <tr key={name}>
                  <th scope="row">
                    {name}
                    <br />
                    <small>{meaning}</small>
                  </th>
                  <td>
                    <strong>{value}</strong>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p>
            <small>
              {breadth.as_of} 종가 기준, {breadth.counted}종목
              {breadth.missing > 0 && `(${breadth.missing}종목은 시세를 받지 못해 뺐습니다)`}. 종목
              목록: <a href="https://en.wikipedia.org/wiki/List_of_S%26P_500_companies">위키백과</a>
              (CC BY-SA 4.0)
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
