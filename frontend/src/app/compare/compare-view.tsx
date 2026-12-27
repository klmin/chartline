"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { type Comparison, compareQueries } from "@/lib/api/compare";
import { errorMessage } from "@/lib/api/error-message";
import { CHART_COLORS } from "@/lib/chart-colors";
import { FIRST_DAY, isoDate, rangeFor, VIEW_RANGES } from "@/lib/chart-data";
import { compareHref, MAX_COMPARED, parseCodes, returnAt, returnText } from "@/lib/compare";
import { useChartSettings } from "@/lib/hooks/use-chart-settings";
import { useTheme } from "@/lib/hooks/use-theme";
import { formatPercent } from "@/lib/price-lines";

import { SymbolSearch } from "../symbol-search";
import { ThemeButton } from "../theme-button";
import { CompareChart } from "./compare-chart";

/** 고른 종목은 주소(?codes=)에 둔다. 기간은 종목 차트와 함께 쓴다 */
export function CompareView() {
  const codes = parseCodes(useSearchParams().get("codes"));
  const [today, setToday] = useState(() => new Date());
  const [{ range }, setSettings] = useChartSettings();
  const from = range === "all" ? FIRST_DAY : rangeFor(range, today).from;
  const { data, error, isFetching } = useQuery({
    ...compareQueries.returns(codes, { from, to: isoDate(today) }),
    enabled: codes.length > 0,
    placeholderData: (previous) => previous, // 종목이나 기간을 바꾸는 동안 이전 비교를 그대로 둔다
  });
  return (
    <>
      <header>
        <Link href="/">← 검색</Link>
        <h1>종목 비교</h1>
        <div className="tools">
          {isFetching && <span aria-live="polite">불러오는 중…</span>}
          <div role="group" aria-label="기간" className="segments">
            {VIEW_RANGES.map(({ key, label }) => (
              <button
                key={key}
                type="button"
                aria-pressed={key === range}
                onClick={() => {
                  setToday(new Date());
                  setSettings((s) => ({ ...s, range: key }));
                }}
              >
                {label}
              </button>
            ))}
          </div>
          <ThemeButton />
        </div>
      </header>
      {codes.length < MAX_COMPARED ? (
        <SymbolSearch
          hrefOf={(code) => compareHref(parseCodes([...codes, code].join(",")))}
          autoFocus={codes.length === 0}
        />
      ) : (
        <p className="muted">{MAX_COMPARED}개까지 비교합니다. 더 넣으려면 하나를 빼세요.</p>
      )}
      {codes.length === 0 ? (
        <p>비교할 종목을 검색해 넣으세요.</p>
      ) : error ? (
        <>
          <p role="alert">{errorMessage(error, "비교하지 못했습니다")}</p>
          <Codes codes={codes} />
        </>
      ) : (
        data && <Result data={data} codes={codes} />
      )}
    </>
  );
}

function Result({ data, codes }: { data: Comparison; codes: readonly string[] }) {
  const [hovered, setHovered] = useState<string>();
  const colors = CHART_COLORS[useTheme()].lines;
  const unavailable = data.unavailable.filter((code) => codes.includes(code));
  return (
    <section aria-label="비교 결과" className="card compare">
      {unavailable.length > 0 && (
        <>
          <p role="status">이 기간에 비교할 시세가 없어 뺀 종목이 있습니다.</p>
          <Codes codes={codes} only={unavailable} />
        </>
      )}
      {data.items.length > 0 && (
        <>
          <CompareChart items={data.items} onHover={setHovered} />
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>종목</th>
                  <th>수익률{hovered && ` (${hovered})`}</th>
                  <th>최대 낙폭</th>
                  <th aria-label="빼기" />
                </tr>
              </thead>
              <tbody>
                {data.items.map(({ symbol: { code, name }, points, max_drawdown }, i) => {
                  const value = returnAt(points, hovered);
                  return (
                    <tr key={code}>
                      <td>
                        <i style={{ background: colors[i] }} />
                        <Link href={{ pathname: "/chart", query: { code } }}>{name}</Link>
                      </td>
                      <td>{value === undefined ? "–" : returnText(value)}</td>
                      <td>{formatPercent(max_drawdown)}</td>
                      <td>
                        <Remove codes={codes} code={code} name={name} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="muted">
            {data.base_date} 종가를 0%로 놓은 수익률입니다(그날 쉰 시장은 바로 앞 종가). 이날은 모든
            종목에 시세가 있는 첫날입니다. 수정주가 기준이고 환율은 반영하지 않습니다. 최대 낙폭은
            기간 안의 고점(종가)에서 가장 크게 내린 폭입니다. 출처 {data.source}
          </p>
        </>
      )}
    </section>
  );
}

/** 이름을 모르는 종목도 뺄 수 있게 코드로 늘어놓는다 */
function Codes({ codes, only = codes }: { codes: readonly string[]; only?: readonly string[] }) {
  return (
    <ul aria-label="뺄 수 있는 종목">
      {only.map((code) => (
        <li key={code}>
          {code} <Remove codes={codes} code={code} name={code} />
        </li>
      ))}
    </ul>
  );
}

function Remove({ codes, code, name }: { codes: readonly string[]; code: string; name: string }) {
  return (
    <Link href={compareHref(codes.filter((c) => c !== code))} aria-label={`${name} 빼기`}>
      빼기
    </Link>
  );
}
