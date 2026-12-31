"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { usMarketQueries } from "@/lib/api/us-market";
import { returnText } from "@/lib/compare";
import { timeText, TREND_COLORS } from "@/lib/market-overview";
import { cssColor } from "@/lib/theme";

function Rate({ value }: { value: number | null }) {
  if (value === null) return <td>–</td>;
  const text = returnText(value);
  const color = TREND_COLORS[text.startsWith("+") ? "up" : text.startsWith("-") ? "down" : "flat"];
  return <td style={{ color: color && cssColor(color) }}>{text}</td>;
}

/** 미국 업종 표(ADR 0039) */
export function MarketSectors() {
  const { data, error, errorUpdateCount } = useQuery(usMarketQueries.sectors());
  const failed = error !== null || (!data && errorUpdateCount > 0);
  return (
    <section aria-label="미국 업종" className="card us-market">
      <h2>미국 업종</h2>
      {failed && (
        <p role="alert">
          업종 시세를 {data ? "새로 " : ""}받지 못했습니다. 1분마다 다시 시도합니다.
          {data && " 아래는 마지막으로 받은 값입니다."}
        </p>
      )}
      {!data && !failed && <p>불러오는 중…</p>}
      {data && (
        <>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>업종</th>
                  <th>등락</th>
                  <th>20일 상대</th>
                  <th>60일 상대</th>
                  <th>RSI</th>
                  <th>50일선 거리</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((item) => (
                  <tr key={item.code}>
                    <th scope="row">
                      <Link href={{ pathname: "/chart", query: { code: item.code } }}>
                        {item.name}
                      </Link>{" "}
                      <small>{item.code}</small>
                    </th>
                    <Rate value={item.change_rate} />
                    <Rate value={item.relative_20} />
                    <Rate value={item.relative_60} />
                    <td>{item.rsi?.toFixed(0) ?? "–"}</td>
                    <Rate value={item.from_average} />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            <small>
              업종 ETF 기준입니다. <b>등락</b>은 전 거래일 종가 대비이고
              {data.quoted_at && ` ${timeText(data.quoted_at)} 값입니다`}
              {data.base_change_rate !== null &&
                ` (S&P 500 ETF 인 SPY 는 ${returnText(data.base_change_rate)})`}
              . 나머지는 {data.as_of} 종가까지로 계산합니다.
            </small>
          </p>
          <details>
            <summary>읽는 법</summary>
            <ul>
              <li>
                <b>20일 상대, 60일 상대</b>: 그 거래일 동안의 수익률에서 SPY 의 수익률을 뺀 값. +면
                시장보다 더 올랐거나 덜 내렸습니다. 20일이 높은 순입니다
              </li>
              <li>
                <b>RSI</b>: 최근 14일의 오름폭과 내림폭을 견준 0~100 의 값. 70 이상이면 많이 오른
                상태, 30 이하면 많이 내린 상태로 봅니다
              </li>
              <li>
                <b>50일선 거리</b>: 최근 50일 평균 가격보다 얼마나 위(+)나 아래(-)에 있는지
              </li>
              <li>
                등락을 뺀 값은 배당까지 넣은 가격으로 계산해, 배당을 뺀 곳에서 보는 값과 조금
                다릅니다
              </li>
            </ul>
          </details>
        </>
      )}
      <p>
        <small>
          참고값이며 매매 신호가 아닙니다. 야후의 비공식 시세라 늦거나 틀릴 수 있습니다.
        </small>
      </p>
    </section>
  );
}
