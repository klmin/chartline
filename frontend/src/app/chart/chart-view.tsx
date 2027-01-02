"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Fragment, useMemo, useRef, useState } from "react";

import type { MarketSymbol } from "@/lib/api/symbols";
import { errorMessage, isNotFound } from "@/lib/api/error-message";
import {
  type BarInterval,
  FIRST_DAY,
  INTERVALS,
  intervalOf,
  isoDate,
  MINUTES,
  VWAP_MAX_MINUTES,
  missingText,
  rangeFor,
  rangeOf,
  recentStart,
  VIEW_RANGES,
  type ViewRangeKey,
} from "@/lib/chart-data";
import { compareHref } from "@/lib/compare";
import { codeText } from "@/lib/symbol-name";
import { useChart } from "@/lib/hooks/use-chart";
import { useChartSettings } from "@/lib/hooks/use-chart-settings";
import { useEarnings } from "@/lib/hooks/use-earnings";
import { useQuote } from "@/lib/hooks/use-quote";
import { useVisit } from "@/lib/hooks/use-recent-symbols";
import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { basisText, INDICATORS, indicatorQuery } from "@/lib/indicators";
import { holdings } from "@/lib/holdings";
import { type LiveChart, withQuote } from "@/lib/live-chart";
import { myPrices, NO_PRICES } from "@/lib/my-prices";
import {
  LINE_GROUPS,
  LINE_SETS,
  lineQuery,
  linesOf,
  linesOn,
  pricePrecision,
} from "@/lib/price-lines";

import { BacktestPanel } from "./backtest-panel";
import { Chips } from "./chips";
import { ButtonHelp } from "./button-help";
import { FullscreenButton } from "./fullscreen-button";
import { LastPrice } from "./last-price";
import { IndicatorSettings } from "./indicator-settings";
import { LineSettings } from "./line-settings";
import { Dividends } from "./dividends";
import { Financials } from "./financials";
import { MarketIcon } from "../market-icon";
import { PerAccount } from "../per-account";
import { HoldingPanel } from "./holding-panel";
import { LinesPanel } from "./lines-panel";
import { MyPricesPanel } from "./my-prices";
import { MinuteView } from "./minute-chart";
import { MonthlyReturns } from "./monthly-returns";
import { NotePanel } from "./note-panel";
import { PriceChart, type PriceChartHandle } from "./price-chart";
import { SymbolFeeds } from "./symbol-feeds";
import { SymbolPosts } from "../community/symbol-posts";
import { SymbolInfo } from "./symbol-info";
import { WatchButton } from "./watch-button";
import { YearRange } from "./year-range";

/** 가질 수 있는 종류. 지수·환율·선물은 한 주의 값이 아니다 */
const HOLDABLE: ReadonlySet<string> = new Set(["stock", "etf", "crypto"]);

/** 일봉의 날짜가 거래일과 같은 종류. 선물은 전날 저녁부터고 환율과 코인은 마감이 없다 */
const DAILY_CLOSE: ReadonlySet<string> = new Set(["stock", "etf", "index"]);

/** 정적 내보내기라 종목은 경로가 아니라 쿼리(?code=)로 받는다(ADR 0006) */
export function ChartView() {
  const code = useSearchParams().get("code")?.trim();
  if (code) return <SymbolChart key={code} code={code} />;
  return <h1>종목을 고르세요</h1>;
}

/** 왼쪽에 차트, 오른쪽에 지표·금액선 선택과 금액선 표를 둔다. 창이 좁으면 오른쪽 칸이 차트 아래로 간다 */
function SymbolChart({ code }: { code: string }) {
  // 보이는 기간의 끝. 이 화면을 열거나 여기서 기간을 고른 순간으로 고정한다(자정에 보던 자리를 옮기지 않는다)
  const [today, setToday] = useState(() => new Date());
  const [settings, setSettings] = useChartSettings();
  const { range, interval, turnover, cost, dividends, toggles, lineToggles, lineParams } = settings;
  const { indicatorParams, indicatorColors } = settings;
  const layout = useRef<HTMLDivElement>(null);
  const priceChart = useRef<PriceChartHandle>(null);
  const lineSets = LINE_SETS.filter((s) => lineToggles[s.key]);
  const indicators = indicatorQuery(toggles, indicatorParams);
  const from = range === "all" ? FIRST_DAY : rangeFor(range, today).from;
  const {
    data: received,
    error,
    clipped,
    isPlaceholderData,
    loading,
  } = useChart(
    code,
    {
      ...(interval !== "1d" && { interval }),
      ...indicators,
      ...lineQuery(lineToggles, lineParams),
    },
    from,
    recentStart(today),
  );
  const symbolCode = code.toUpperCase();
  const [minutes, setMinutes] = useState(false); // 분봉을 보는 중. 다른 종목까지 이어 가지 않는다(ADR 0055)
  const hasVwap = minutes && settings.minutes <= VWAP_MAX_MINUTES;
  const drawnToggles = { ...toggles, vwap: toggles.vwap && hasVwap };
  const { item, receivedAt } = useQuote(symbolCode, !!received || !isNotFound(error));
  const data = useMemo(() => (received ? withQuote(received, item) : undefined), [received, item]);

  // 같은 기간을 다시 눌러도 새 객체라 끌어서 옮긴 화면이 그 기간으로 돌아온다.
  // 봉이 바뀌면 봉 번호의 뜻도 바뀌므로, 새 봉을 받았을 때 고른 기간으로 다시 맞춘다. 모자라던 앞쪽 봉을 받았을 때도 그렇다
  const shown = data?.interval;
  const view = useMemo(
    () => ({ from, interval: shown, clipped, today }),
    [from, shown, clipped, today],
  );
  const select = (key: ViewRangeKey) => {
    setToday(new Date());
    setSettings((s) => ({ ...s, range: key }));
  };

  useVisit(data?.symbol);

  // 일봉을 받지 못해도 분봉은 보인다
  const unknown = useMemo<MarketSymbol>(
    () => ({ code: symbolCode, name: symbolCode, market: "", kind: "stock" }),
    [symbolCode],
  );

  const { value: allPrices, saved } = useStoredValue(myPrices);
  const mine = allPrices?.[symbolCode] ?? NO_PRICES;
  const { value: owned } = useStoredValue(holdings);
  const paid = owned?.find((item) => item.code === symbolCode)?.price;
  // 같은 참조여야 차트를 다시 만들지 않는다
  const drawnPrices = useMemo(
    () => (cost && paid !== undefined ? [...mine, { price: paid, memo: "산 평균 가격" }] : mine),
    [mine, cost, paid],
  );
  const close = data?.current ?? data?.candles.at(-1)?.c; // 현재가. 모르면 마지막 종가
  const hasPreviousClose =
    !!data &&
    data.interval === "1d" &&
    DAILY_CLOSE.has(data.symbol.kind) &&
    symbolCode !== "DX-Y.NYB"; // 달러인덱스는 지수지만 선물처럼 저녁에 연다
  const holdable = !!data && HOLDABLE.has(data.symbol.kind);
  const { earnings, failed: earningsFailed } = useEarnings(
    symbolCode,
    close !== undefined && data?.symbol.kind === "stock",
  );
  const hasEarnings = !!earnings?.days.length;
  const precision = pricePrecision(code, close);
  const missing = data?.missing.filter((day) => day >= view.from) ?? []; // 고른 기간의 것만 알린다
  const hasLines = lineSets.length > 0;
  // 새 응답을 기다리는 동안은 지난 응답의 선과 근거(패널)를 함께 둔다. 끈 것은 바로 뺀다
  const lines = useMemo(() => linesOn(data?.lines, lineToggles), [data?.lines, lineToggles]);
  const noLines =
    data && !isPlaceholderData && data.candles.length > 0
      ? lineSets.filter(({ formula }) => linesOf(lines, formula).length === 0)
      : [];
  return (
    <>
      <header>
        <div className="symbol-head">
          <h1 className="symbol-title">
            <MarketIcon code={symbolCode} name={data?.symbol.name ?? code} />
            <span>
              {data?.symbol.name ?? code}{" "}
              {data && data.symbol.name !== code && <small>{codeText(code)}</small>}
            </span>
          </h1>
          <WatchButton code={code} symbol={data?.symbol} />
        </div>
        {data && (
          <LastPrice
            candles={data.candles}
            precision={precision}
            item={item}
            receivedAt={receivedAt}
          />
        )}
        <Link href={compareHref([code])} className="button">
          다른 종목과 비교
        </Link>
        {data && (
          <p className="muted">
            {sourceText(data, minutes ? `${settings.minutes}m` : data.interval)}
          </p>
        )}
      </header>
      {close !== undefined && data?.symbol.kind === "stock" && (
        <SymbolInfo
          code={symbolCode}
          to={isoDate(today)}
          next={earnings?.next}
          earningsFailed={earningsFailed}
        />
      )}
      {/* 전체 화면에서도 금액선의 근거(옆 칸)를 함께 보인다 */}
      <div ref={layout} className="chart-layout">
        <section aria-label="차트" className="card" data-loading={loading}>
          <div className="tools">
            {minutes ? (
              <div role="group" aria-label="분봉 길이" className="segments">
                {MINUTES.map((m) => (
                  <button
                    key={m}
                    type="button"
                    aria-label={`${m}분봉`}
                    aria-pressed={m === settings.minutes}
                    onClick={() => setSettings((s) => ({ ...s, minutes: m }))}
                  >
                    {m}
                  </button>
                ))}
              </div>
            ) : (
              <div role="group" aria-label="기간" className="segments">
                {VIEW_RANGES.map((r) => (
                  <button
                    key={r.key}
                    type="button"
                    aria-pressed={r.key === range}
                    onClick={() => select(r.key)}
                  >
                    {r.label}
                  </button>
                ))}
              </div>
            )}
            <div role="group" aria-label="봉" className="segments">
              <button
                type="button"
                aria-label="분봉"
                aria-pressed={minutes}
                onClick={() => {
                  setMinutes(true);
                  setSettings((s) => ({ ...s, interval: "1d" })); // 전일 종가를 일봉에서 찾는다
                }}
              >
                분
              </button>
              {INTERVALS.map(({ key, label, bar }) => (
                <button
                  key={key}
                  type="button"
                  aria-label={bar}
                  aria-pressed={!minutes && key === interval}
                  onClick={() => {
                    setMinutes(false);
                    setSettings((s) => ({ ...s, interval: key, range: rangeOf(key, s.range) }));
                  }}
                >
                  {label}
                </button>
              ))}
            </div>
            {/* 좁은 화면에서는 한 줄로 두고 옆으로 민다 */}
            <div className="options">
              {minutes && hasPreviousClose && (
                <button
                  type="button"
                  aria-pressed={settings.previousClose}
                  className="toggle"
                  onClick={() => setSettings((s) => ({ ...s, previousClose: !s.previousClose }))}
                >
                  전일 종가
                </button>
              )}
              {!minutes && (
                <>
                  {data?.turnover && (
                    <button
                      type="button"
                      aria-pressed={turnover}
                      className="toggle"
                      onClick={() => setSettings((s) => ({ ...s, turnover: !s.turnover }))}
                    >
                      거래대금 막대
                    </button>
                  )}
                  {!!data?.dividends.length && (
                    <button
                      type="button"
                      aria-pressed={dividends}
                      className="toggle"
                      onClick={() => setSettings((s) => ({ ...s, dividends: !s.dividends }))}
                    >
                      배당락일
                    </button>
                  )}
                  {hasEarnings && (
                    <button
                      type="button"
                      aria-pressed={settings.earnings}
                      className="toggle"
                      onClick={() => setSettings((s) => ({ ...s, earnings: !s.earnings }))}
                    >
                      실적 발표일
                    </button>
                  )}
                </>
              )}
              {paid !== undefined && (
                <button
                  type="button"
                  aria-pressed={cost}
                  className="toggle"
                  onClick={() => setSettings((s) => ({ ...s, cost: !s.cost }))}
                >
                  산 가격 선
                </button>
              )}
              {data && data.candles.length > 0 && (
                <button type="button" onClick={() => priceChart.current?.save()}>
                  이미지 저장
                </button>
              )}
              <FullscreenButton target={layout} />
            </div>
            <ButtonHelp turnover={!!data?.turnover} />
            {/* 자리를 차지하면 단추 줄이 바뀌어 차트가 밀린다. 눈에는 카드 위쪽의 줄로 보인다(globals.css) */}
            <span aria-live="polite" className="visually-hidden">
              {loading && "불러오는 중…"}
            </span>
          </div>
          {minutes ? (
            <MinuteView
              ref={priceChart}
              symbol={data?.symbol ?? unknown}
              minutes={settings.minutes}
              indicators={indicators}
              daily={settings.previousClose && hasPreviousClose ? data : undefined}
              showVwap={drawnToggles.vwap}
              colors={indicatorColors}
              lines={lines}
              mine={drawnPrices}
              precision={precision}
            />
          ) : (
            <>
              {missing.length > 0 && <p role="status">{missingText(missing)}</p>}
              {error && data && (
                <p role="status">
                  {clipped
                    ? "전체 기간을 받지 못해 최근 봉만 보입니다. 5분마다 다시 시도합니다."
                    : "새 시세를 받지 못해 마지막으로 받은 차트를 보입니다."}
                </p>
              )}
              {error && !data ? (
                <p role="alert">{errorMessage(error, "차트를 불러오지 못했습니다")}</p>
              ) : !data ? (
                <p>불러오는 중…</p>
              ) : data.candles.length === 0 ? (
                <p>시세가 없습니다</p>
              ) : (
                <>
                  {data.year_range && (
                    <YearRange range={data.year_range} close={close} precision={precision} />
                  )}
                  <PriceChart
                    ref={priceChart}
                    chart={data}
                    view={view}
                    turnover={turnover}
                    dividends={dividends}
                    earnings={settings.earnings ? earnings?.days : undefined}
                    lines={lines}
                    mine={drawnPrices}
                    colors={indicatorColors}
                    precision={precision}
                  />
                  {settings.earnings && hasEarnings && (
                    <p className="muted">
                      실적 발표일은 최근 약 5년 반입니다. 장이 끝난 뒤에 발표하면 가격은 다음 봉에서
                      움직일 수 있습니다. 국내 종목의 잠정 실적은 들어 있지 않습니다. 출처{" "}
                      {earnings.source}
                    </p>
                  )}
                  {lines.length + drawnPrices.length > 0 && (
                    <p className="muted">
                      가격축의 이름표는 겹치면 일부만 보입니다. 모든 가격은 표와 보유 칸에 있습니다.
                    </p>
                  )}
                </>
              )}
            </>
          )}
          {/* 금액선·지표는 참고값이다 — 계산 근거를 함께 보여 준다(AGENTS.md) */}
          {basisText(drawnToggles, indicatorParams) && (
            <p className="muted">
              계산({intervalOf(minutes ? `${settings.minutes}m` : (shown ?? interval)).bar}):{" "}
              {basisText(drawnToggles, indicatorParams)}.{" "}
              {minutes ? "최근 봉만 받아 계산한다." : "받을 수 있는 첫 봉부터 계산한다."}
            </p>
          )}
        </section>
        <aside aria-label="지표와 금액선">
          <div className="card">
            <Chips
              legend="지표"
              items={INDICATORS.filter((i) => hasVwap || !i.minuteOnly)}
              checked={toggles}
              onToggle={(key, on) =>
                setSettings((s) => ({ ...s, toggles: { ...s.toggles, [key]: on } }))
              }
            />
            <IndicatorSettings
              toggles={drawnToggles}
              params={indicatorParams}
              colors={indicatorColors}
              onApply={({ params, colors }) =>
                setSettings((s) => ({ ...s, indicatorParams: params, indicatorColors: colors }))
              }
            />
            {LINE_GROUPS.map((group) => (
              <Fragment key={group.key}>
                <Chips
                  legend={group.label}
                  items={LINE_SETS.filter((s) => s.group === group.key)}
                  checked={lineToggles}
                  onToggle={(key, on) =>
                    setSettings((s) => ({ ...s, lineToggles: { ...s.lineToggles, [key]: on } }))
                  }
                />
                {/* 이유를 적은 카드는 화면 밖에 있어, 누른 자리에서 알린다 */}
                {noLines
                  .filter((s) => s.group === group.key)
                  .map(({ key, label }) => (
                    <p key={key} role="status" className="no-lines">
                      {label}: 지금은 선이 없습니다. <a href={`#lines-${key}`}>이유 보기</a>
                    </p>
                  ))}
              </Fragment>
            ))}
          </div>
          <PerAccount>
            <MyPricesPanel code={symbolCode} prices={mine} saved={saved} close={close} />
            {holdable && close !== undefined && (
              <HoldingPanel code={symbolCode} name={data.symbol.name} close={close} />
            )}
            <NotePanel key={`note-${symbolCode}`} code={symbolCode} known={close !== undefined} />
          </PerAccount>
          {data?.symbol.kind === "stock" && (
            <>
              <Financials code={symbolCode} />
              <SymbolFeeds key={symbolCode} code={symbolCode} />
            </>
          )}
          {data && <SymbolPosts code={symbolCode} />}
          {hasLines && (minutes || interval !== "1d") && (
            <p className="muted">금액선은 봉을 바꿔도 일봉으로 계산합니다.</p>
          )}
          {lineSets.map(({ key, label, formula }) => (
            <div key={key} id={`lines-${key}`} className="card">
              {isPlaceholderData && linesOf(lines, formula).length === 0 ? (
                <p>금액선을 계산하는 중…</p>
              ) : (
                data &&
                data.candles.length > 0 && (
                  <LinesPanel
                    set={key}
                    formula={formula}
                    params={lineParams[key]}
                    lines={lines}
                    sizeFor={holdable ? symbolCode : undefined}
                    precision={precision}
                  />
                )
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
        {(data || !isNotFound(error)) && (
          <BacktestPanel
            key={code}
            code={code}
            precision={precision}
            lineParams={Object.fromEntries(lineSets.map(({ key }) => [key, lineParams[key]]))}
          />
        )}
        {/* 차트를 받은 뒤에 부른다 — 서버가 받아 둔 일봉을 함께 써 제공처를 다시 부르지 않는다 */}
        {close !== undefined && (
          <>
            <MonthlyReturns code={symbolCode} to={isoDate(today)} />
            <Dividends code={symbolCode} to={isoDate(today)} />
          </>
        )}
      </div>
    </>
  );
}

/** "KOSPI · 일봉 · 수정주가 · 출처 yfinance" */
function sourceText({ symbol, adjusted, source }: LiveChart, interval: BarInterval): string {
  return [
    symbol.market,
    intervalOf(interval).bar,
    interval.endsWith("m") ? "배당 미반영" : adjusted ? "수정주가" : "원주가",
    `출처 ${source}`,
  ]
    .filter(Boolean)
    .join(" · ");
}
