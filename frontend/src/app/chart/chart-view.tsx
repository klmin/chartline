"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { chartQueries } from "@/lib/api/chart";
import { errorMessage, isNotFound } from "@/lib/api/error-message";
import { missingText, RANGES, rangeFor, type RangeKey } from "@/lib/chart-data";
import { useChartSettings } from "@/lib/hooks/use-chart-settings";
import { basisText, INDICATORS, indicatorQuery } from "@/lib/indicators";
import { LINE_SETS, lineQuery, NO_LINES, pricePrecision } from "@/lib/price-lines";

import { ThemeButton } from "../theme-button";
import { BacktestPanel } from "./backtest-panel";
import { LineSettings } from "./line-settings";
import { LinesPanel } from "./lines-panel";
import { PriceChart } from "./price-chart";
import { WatchButton } from "./watch-button";

/** 정적 내보내기라 종목은 경로가 아니라 쿼리(?code=)로 받는다(ADR 0006) */
export function ChartView() {
  const code = useSearchParams().get("code")?.trim();
  return (
    <>
      <header>
        <Link href="/">← 검색</Link>
        <ThemeButton />
      </header>
      {code ? <SymbolChart code={code} /> : <h1>종목을 고르세요</h1>}
    </>
  );
}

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

  return (
    <section>
      <h1>
        {data?.symbol.name ?? code} {data && data.symbol.name !== code && <small>{code}</small>}
      </h1>
      <WatchButton code={code} symbol={data?.symbol} />
      {data && (
        <p>
          {[
            data.symbol.market,
            "일봉",
            data.adjusted ? "수정주가" : "원주가",
            `출처 ${data.source}`,
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      )}
      {data && data.missing.length > 0 && <p role="status">{missingText(data.missing)}</p>}
      <div role="group" aria-label="기간">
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
        {isFetching && <span aria-live="polite"> 불러오는 중…</span>}
      </div>
      <fieldset>
        <legend>지표</legend>
        {INDICATORS.map((i) => (
          <label key={i.key}>
            <input
              type="checkbox"
              checked={toggles[i.key]}
              onChange={(e) =>
                setSettings((s) => ({
                  ...s,
                  toggles: { ...s.toggles, [i.key]: e.target.checked },
                }))
              }
            />
            {i.label}
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>금액선</legend>
        {LINE_SETS.map(({ key, label }) => (
          <label key={key}>
            <input
              type="checkbox"
              checked={lineToggles[key]}
              onChange={(e) =>
                setSettings((s) => ({
                  ...s,
                  lineToggles: { ...s.lineToggles, [key]: e.target.checked },
                }))
              }
            />
            {label}
          </label>
        ))}
      </fieldset>
      {lineSets.map(({ key, label, formula }) => (
        <LineSettings
          key={key}
          label={label}
          formula={formula}
          params={lineParams[key] ?? {}}
          onApply={(params) =>
            setSettings((s) => ({ ...s, lineParams: { ...s.lineParams, [key]: params } }))
          }
        />
      ))}
      {/* 금액선·지표는 참고값이다 — 계산 근거를 함께 보여 준다(AGENTS.md) */}
      {basisText(toggles) && (
        <p>계산: {basisText(toggles)}. 요청 기간 앞 250봉 이상을 더 받아 계산한 뒤 자른다.</p>
      )}
      {error ? (
        <p role="alert">{errorMessage(error, "차트를 불러오지 못했습니다")}</p>
      ) : isPending ? (
        <p>불러오는 중…</p>
      ) : data.candles.length === 0 ? (
        <p>이 기간에는 시세가 없습니다</p>
      ) : (
        <>
          {/* 이전 응답을 잠시 보여 주는 동안은 선을 그리지 않는다 — 근거(패널)와 같은 응답의 선만 보인다 */}
          <PriceChart
            chart={data}
            lines={lineSets.length > 0 && !isPlaceholderData ? data.lines : NO_LINES}
            precision={pricePrecision(code)}
          />
          {isPlaceholderData
            ? lineSets.length > 0 && <p>금액선을 계산하는 중…</p>
            : lineSets.map((s) => (
                <LinesPanel
                  key={s.key}
                  set={s.key}
                  formula={s.formula}
                  params={lineParams[s.key]}
                  lines={data.lines}
                  candles={data.candles}
                  precision={pricePrecision(code)}
                />
              ))}
        </>
      )}
      {/* 차트를 다시 받다 실패해도 백테스트 결과는 남긴다. 없는 종목에서만 숨긴다 */}
      {!isNotFound(error) && (
        <BacktestPanel
          key={code}
          code={code}
          precision={pricePrecision(code)}
          buyParams={lineToggles.buy ? lineParams.buy : undefined}
        />
      )}
    </section>
  );
}
