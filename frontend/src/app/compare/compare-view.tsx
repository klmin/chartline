"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useRef, useState } from "react";

import { type Comparison, compareQueries } from "@/lib/api/compare";
import { errorMessage } from "@/lib/api/error-message";
import { CHART_COLORS } from "@/lib/chart-colors";
import { FIRST_DAY, isoDate, rangeFor, VIEW_RANGES } from "@/lib/chart-data";
import {
  compareHref,
  endedEarly,
  MAX_COMPARED,
  parseCodes,
  returnAt,
  returnText,
} from "@/lib/compare";
import { useChartSettings } from "@/lib/hooks/use-chart-settings";
import { useTheme } from "@/lib/hooks/use-theme";
import { formatPercent } from "@/lib/price-lines";

import { SymbolName } from "../symbol-name";
import { SymbolSearch } from "../symbol-search";
import { Correlations } from "./correlations";
import { CompareChart } from "./compare-chart";
import { QuickPicks } from "./quick-picks";

/** 고른 종목은 주소(?codes=)에 둔다. 기간은 종목 차트와 따로 기억한다 */
export function CompareView() {
  const codes = parseCodes(useSearchParams().get("codes"));
  const [today, setToday] = useState(() => new Date());
  const [{ compareRange: range }, setSettings] = useChartSettings();
  const from = range === "all" ? FIRST_DAY : rangeFor(range, today).from;
  const { data, error, isFetching } = useQuery({
    ...compareQueries.returns(codes, { from, to: isoDate(today) }),
    enabled: codes.length > 0,
    // 종목이나 기간을 바꾸는 동안 이전 비교를 그대로 둔다. 겹치는 종목이 없으면 다른 비교다
    placeholderData: (previous) =>
      previous?.items.some(({ symbol }) => codes.includes(symbol.code)) ? previous : undefined,
  });
  // 누른 것이 화면에서 사라질 때 초점을 남는 곳으로 옮긴다. 안 하면 키보드로 처음부터 다시 와야 한다
  const title = useRef<HTMLHeadingElement>(null);
  const focusTitle = () => title.current?.focus({ preventScroll: true });
  return (
    <>
      <header>
        <h1 ref={title} tabIndex={-1}>
          종목 비교
        </h1>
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
                  setSettings((s) => ({ ...s, compareRange: key }));
                }}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </header>
      {codes.length < MAX_COMPARED ? (
        <SymbolSearch
          hrefOf={(code) => compareHref(parseCodes([...codes, code].join(",")))}
          onPick={() => {
            if (codes.length + 1 === MAX_COMPARED) focusTitle();
          }}
          autoFocus={codes.length === 0}
        />
      ) : (
        <p className="muted">{MAX_COMPARED}개까지 비교합니다. 더 넣으려면 하나를 빼세요.</p>
      )}
      <QuickPicks codes={codes} onPick={focusTitle} />
      {codes.length === 0 ? (
        <p>비교할 종목을 검색해 넣으세요.</p>
      ) : error ? (
        <>
          <p role="alert">{errorMessage(error, "비교하지 못했습니다")}</p>
          <Codes codes={codes} onRemove={focusTitle} />
        </>
      ) : (
        data && <Result data={data} codes={codes} onRemove={focusTitle} />
      )}
    </>
  );
}

function Result({
  data,
  codes,
  onRemove,
}: {
  data: Comparison;
  codes: readonly string[];
  onRemove: () => void;
}) {
  const [hovered, setHovered] = useState<string>();
  const colors = CHART_COLORS[useTheme()].lines;
  const ended = endedEarly(data.items);
  const unavailable = data.unavailable.filter((code) => codes.includes(code));
  return (
    <section aria-label="비교 결과" className="card compare">
      {unavailable.length > 0 && (
        <>
          <p role="status">이 기간에 비교할 시세를 받지 못해 뺀 종목이 있습니다.</p>
          <Codes codes={codes} only={unavailable} onRemove={onRemove} />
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
                        <span className="line-of">
                          <i style={{ background: colors[i] }} />
                          <Link href={{ pathname: "/chart", query: { code } }}>
                            <SymbolName code={code} name={name} />
                          </Link>
                        </span>
                        {ended.has(code) && <small> {ended.get(code)}까지의 시세</small>}
                      </td>
                      <td>{value === undefined ? "–" : returnText(value)}</td>
                      <td>{formatPercent(max_drawdown)}</td>
                      <td>
                        <Remove codes={codes} code={code} name={name} onRemove={onRemove} />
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
          <Correlations items={data.items} pairs={data.correlations} />
        </>
      )}
    </section>
  );
}

/** 이름을 모르는 종목도 뺄 수 있게 코드로 늘어놓는다 */
function Codes({
  codes,
  only = codes,
  onRemove,
}: {
  codes: readonly string[];
  only?: readonly string[];
  onRemove: () => void;
}) {
  return (
    <ul aria-label="뺄 수 있는 종목">
      {only.map((code) => (
        <li key={code}>
          {code} <Remove codes={codes} code={code} name={code} onRemove={onRemove} />
        </li>
      ))}
    </ul>
  );
}

function Remove({
  codes,
  code,
  name,
  onRemove,
}: {
  codes: readonly string[];
  code: string;
  name: string;
  onRemove: () => void;
}) {
  return (
    <Link
      href={compareHref(codes.filter((c) => c !== code))}
      aria-label={`${name} 빼기`}
      onClick={onRemove}
    >
      빼기
    </Link>
  );
}
