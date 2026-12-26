"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { type Chart, chartQueries } from "@/lib/api/chart";
import { errorMessage, isNotFound } from "@/lib/api/error-message";
import { missingText, RANGES, rangeFor, type RangeKey } from "@/lib/chart-data";
import { useChartSettings } from "@/lib/hooks/use-chart-settings";
import { basisText, INDICATORS, indicatorQuery } from "@/lib/indicators";
import { LINE_GROUPS, LINE_SETS, lineQuery, NO_LINES, pricePrecision } from "@/lib/price-lines";

import { ThemeButton } from "../theme-button";
import { BacktestPanel } from "./backtest-panel";
import { Chips } from "./chips";
import { LastPrice } from "./last-price";
import { LineSettings } from "./line-settings";
import { LinesPanel } from "./lines-panel";
import { PriceChart } from "./price-chart";
import { WatchButton } from "./watch-button";

/** 정적 내보내기라 종목은 경로가 아니라 쿼리(?code=)로 받는다(ADR 0006) */
export function ChartView() {
  const code = useSearchParams().get("code")?.trim();
  if (code) return <SymbolChart code={code} />;
  return (
    <header>
      <Link href="/">← 검색</Link>
      <h1>종목을 고르세요</h1>
      <ThemeButton />
    </header>
  );
}

/** 왼쪽에 차트, 오른쪽에 지표·금액선 선택과 금액선 표를 둔다. 창이 좁으면 오른쪽 칸이 차트 아래로 간다 */
function SymbolChart({ code }: { code: string }) {
  const [rangeKey, setRangeKey] = useState<RangeKey>("1y");
  // 범위는 고른 순간의 날짜로 고정한다(렌더마다 오늘을 다시 계산하면 쿼리 키가 바뀐다)
  const [range, setRange] = useState(() => rangeFor("1y"));
  const [{ toggles, lineToggles, lineParams }, setSettings] = useChartSettings();
  const lineSets = LINE_SETS.filter((s) => lineToggles[s.key]);
  const { data, error, isPending, isFetching, isPlaceholderData } = useQuery({
    ...chartQueries.daily(code, range, {
      ...indicatorQuery(toggles),
      ...lineQuery(lineToggles, lineParams),
    }),
    placeholderData: (previous) => previous, // 기간을 바꾸는 동안 이전 차트를 그대로 둔다
  });

  const select = (key: RangeKey) => {
    setRangeKey(key);
    setRange(rangeFor(key));
  };

  const precision = pricePrecision(code);
  const hasLines = lineSets.length > 0;
  // 이전 응답을 잠시 보여 주는 동안은 선을 그리지 않는다 — 근거(패널)와 같은 응답의 선만 보인다
  const lines = hasLines && data && !error && !isPlaceholderData ? data.lines : NO_LINES;
  return (
    <>
      <header>
        <Link href="/">← 검색</Link>
        <h1>
          {data?.symbol.name ?? code} {data && data.symbol.name !== code && <small>{code}</small>}
        </h1>
        {data && <LastPrice candles={data.candles} precision={precision} />}
        <WatchButton code={code} symbol={data?.symbol} />
        {data && <p className="muted">{sourceText(data)}</p>}
        <div className="tools">
          {isFetching && <span aria-live="polite">불러오는 중…</span>}
          <div role="group" aria-label="기간" className="segments">
            {RANGES.map((r) => (
              <button
                key={r.key}
                type="button"
                aria-pressed={r.key === rangeKey}
                onClick={() => select(r.key)}
              >
                {r.label}
              </button>
            ))}
          </div>
          <ThemeButton />
        </div>
      </header>
      <div className="chart-layout">
        <section aria-label="차트" className="card">
          {data && data.missing.length > 0 && <p role="status">{missingText(data.missing)}</p>}
          {error ? (
            <p role="alert">{errorMessage(error, "차트를 불러오지 못했습니다")}</p>
          ) : isPending ? (
            <p>불러오는 중…</p>
          ) : data.candles.length === 0 ? (
            <p>이 기간에는 시세가 없습니다</p>
          ) : (
            <PriceChart chart={data} lines={lines} precision={precision} />
          )}
          {lines.length > 0 && (
            <p className="muted">
              가격축의 이름표는 겹치면 일부만 보입니다. 모든 가격은 금액선 표에 있습니다.
            </p>
          )}
          {/* 금액선·지표는 참고값이다 — 계산 근거를 함께 보여 준다(AGENTS.md) */}
          {basisText(toggles) && (
            <p className="muted">
              계산: {basisText(toggles)}. 요청 기간 앞 250봉 이상을 더 받아 계산한 뒤 자른다.
            </p>
          )}
        </section>
        <aside aria-label="지표와 금액선">
          <div className="card">
            <Chips
              legend="지표"
              items={INDICATORS}
              checked={toggles}
              onToggle={(key, on) =>
                setSettings((s) => ({ ...s, toggles: { ...s.toggles, [key]: on } }))
              }
            />
            {LINE_GROUPS.map((group) => (
              <Chips
                key={group.key}
                legend={group.label}
                items={LINE_SETS.filter((s) => s.group === group.key)}
                checked={lineToggles}
                onToggle={(key, on) =>
                  setSettings((s) => ({ ...s, lineToggles: { ...s.lineToggles, [key]: on } }))
                }
              />
            ))}
          </div>
          {hasLines && isPlaceholderData && !error && <p>금액선을 계산하는 중…</p>}
          {lineSets.map(({ key, label, formula }) => (
            <div key={key} className="card">
              {!error && !isPlaceholderData && data && data.candles.length > 0 && (
                <LinesPanel
                  set={key}
                  formula={formula}
                  params={lineParams[key]}
                  lines={data.lines}
                  candles={data.candles}
                  precision={precision}
                />
              )}
              {/* 계산하지 못해도 남긴다 — 잘못된 설정은 여기서 되돌린다 */}
              <LineSettings
                label={label}
                formula={formula}
                params={lineParams[key] ?? {}}
                onApply={(params) =>
                  setSettings((s) => ({ ...s, lineParams: { ...s.lineParams, [key]: params } }))
                }
              />
            </div>
          ))}
        </aside>
        {/* 차트를 다시 받다 실패해도 백테스트 결과는 남긴다. 없는 종목에서만 숨긴다 */}
        {!isNotFound(error) && (
          <BacktestPanel
            key={code}
            code={code}
            precision={precision}
            lineParams={Object.fromEntries(lineSets.map(({ key }) => [key, lineParams[key]]))}
          />
        )}
      </div>
    </>
  );
}

/** "KOSPI · 일봉 · 수정주가 · 출처 yfinance" */
function sourceText({ symbol, adjusted, source }: Chart): string {
  return [symbol.market, "일봉", adjusted ? "수정주가" : "원주가", `출처 ${source}`]
    .filter(Boolean)
    .join(" · ");
}
