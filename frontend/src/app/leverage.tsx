"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { usMarketQueries } from "@/lib/api/us-market";
import { timeText } from "@/lib/market-overview";

import { RateText } from "./rate-text";

const MULTIPLES = ["1배", "2배", "3배", "인버스", "인버스 2배", "인버스 3배"] as const;

/** 업종·지수마다 배수별 ETF(ADR 0039). 펼쳤을 때만 받는다 */
export function Leverage() {
  const [open, setOpen] = useState(false);
  const { data, error, errorUpdateCount } = useQuery({
    ...usMarketQueries.leverage(),
    enabled: open,
  });
  const failed = error !== null || (!data && errorUpdateCount > 0);
  return (
    <section aria-label="레버리지·인버스 ETF" className="card us-market">
      <details onToggle={(event) => setOpen(event.currentTarget.open)}>
        <summary>
          <h2>레버리지·인버스 ETF</h2> <small>위험이 큰 상품입니다. 눌러서 펼치기</small>
        </summary>
        <ul className="warning">
          <li>
            <b>인버스</b>는 지수가 내릴 때 오르고, 오를 때 내리는 상품입니다.
          </li>
          <li>
            2배와 3배는 <b>하루 등락</b>의 배수입니다. 오래 들고 있으면 지수의 배수와 달라지고
            손실이 커질 수 있습니다.
          </li>
          <li>
            어떤 상품이 있는지 보이는 표이며 <b>추천이 아닙니다</b>.
          </li>
        </ul>
        {failed && (
          <p role="alert">
            시세를 {data ? "새로 " : ""}받지 못했습니다. 1분마다 다시 시도합니다.
            {data && " 아래는 마지막으로 받은 값입니다."}
          </p>
        )}
        {!data && !failed && <p>불러오는 중…</p>}
        {data && (
          <>
            {/* 좁은 화면에서는 CSS 로 줄마다 접어 보인다. 그때도 표로 읽히게 role 을 적는다 */}
            <table role="table" className="leverage">
              <thead role="rowgroup">
                <tr role="row">
                  {["업종·지수", ...MULTIPLES].map((name) => (
                    <th key={name} role="columnheader">
                      {name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody role="rowgroup">
                {data.rows.map((row) => (
                  <tr key={row.name} role="row">
                    <th scope="row" role="rowheader">
                      {row.name}
                      {row.note && <small>{row.note}</small>}
                    </th>
                    {row.etfs.map((etf, i) => (
                      <td key={MULTIPLES[i]} role="cell" data-label={MULTIPLES[i]}>
                        {etf ? (
                          <>
                            <Link href={{ pathname: "/chart", query: { code: etf.code } }}>
                              {etf.code.replace(".KS", "")}
                            </Link>
                            <RateText value={etf.change_rate} />
                          </>
                        ) : (
                          <span className="muted">–</span>
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            <p>
              <small>
                전 거래일 종가 대비 등락입니다
                {data.quoted_at && ` (${timeText(data.quoted_at)} 값, 국내는 마지막 거래 값)`}.
                배수와 추종 지수는 2026년 12월에 운용사 자료로 확인했습니다. – 는 확인한 상품이 없는
                칸입니다. 야후의 비공식 시세라 늦거나 틀릴 수 있습니다.
              </small>
            </p>
          </>
        )}
      </details>
    </section>
  );
}
