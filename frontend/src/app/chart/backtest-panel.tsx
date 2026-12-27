import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { getBacktest, type Backtest } from "@/lib/api/backtest";
import { errorMessage } from "@/lib/api/error-message";
import {
  anyDayText,
  AVERAGE_DIGITS,
  comparisonText,
  latestFirst,
  methodLabel,
  METHODS,
  notices,
  reasonText,
  rulesText,
  signedPercent,
  type Summary,
  type Trade,
} from "@/lib/backtest";
import { missingText, RANGES, rangeFor, type RangeKey } from "@/lib/chart-data";
import {
  formatPercent,
  formatPrice,
  formulaText,
  type LineSetKey,
  type LineSetParams,
  paramsQuery,
  paramsText,
} from "@/lib/price-lines";

const NO_PARAMS: LineSetParams = {};

/** 누른 순간의 선택. 화면의 선택과 다르면 아래 결과는 이전 것이다 */
type Request = { formula: string; params?: string; rangeKey: RangeKey; cost: string };

/** 매매 방식 하나의 백테스트(ADR 0013, 0024). 눌러야 계산한다. lineParams 는 화면에 켜 둔 금액선에서 바꾼 설정이다.
 *  과거에 가장 좋았던 방식을 고르게 만들지 않으려고 여러 방식을 한 표에 늘어놓지 않는다(ADR 0024 7항) */
export function BacktestPanel({
  code,
  precision,
  lineParams = NO_PARAMS,
}: {
  code: string;
  precision: number;
  lineParams?: LineSetParams;
}) {
  const [methodKey, setMethodKey] = useState<LineSetKey>("buy");
  const [rangeKey, setRangeKey] = useState<RangeKey>("5y");
  const [cost, setCost] = useState("0.15"); // %. 서버 기본값과 같다
  const { mutate, variables, data, error, isPending } = useMutation({
    mutationFn: ({ rangeKey, cost, ...method }: Request) =>
      getBacktest(code, { ...rangeFor(rangeKey), cost: Number(cost) / 100, ...method }),
    networkMode: "always", // 오프라인이면 조용히 멈추지 않고 실패로 알린다
  });

  const method = METHODS.find((m) => m.key === methodKey)!;
  const params = lineParams[methodKey];
  const request: Request = {
    formula: method.formula,
    params: paramsQuery(params),
    rangeKey,
    cost,
  };
  const changed = paramsText(params ?? {});
  const sameMethod = variables?.formula === request.formula;

  const run = (event: FormEvent) => {
    event.preventDefault();
    mutate(request);
  };

  return (
    <section aria-label="백테스트" className="card backtest">
      <h2>백테스트</h2>
      <p>
        고른 매매 방식의 가격대로 사고팔았다면 어땠을지 과거 시세로 계산해 단순 보유와 비교합니다.
      </p>
      {changed && (
        <p>
          화면에서 바꾼 {method.label} 설정({changed})으로 계산합니다. 과거 성적이 가장 좋은 값을
          골라도 앞으로 좋다는 뜻은 아닙니다.
        </p>
      )}
      <form onSubmit={run}>
        <label>
          방식{" "}
          <select value={methodKey} onChange={(e) => setMethodKey(e.target.value as LineSetKey)}>
            {METHODS.map((m) => (
              <option key={m.key} value={m.key}>
                {m.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          기간{" "}
          <select value={rangeKey} onChange={(e) => setRangeKey(e.target.value as RangeKey)}>
            {RANGES.map((r) => (
              <option key={r.key} value={r.key}>
                {r.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          비용(%, 살 때와 팔 때 각각){" "}
          <input
            type="number"
            required
            min={0}
            max={2}
            step={0.001}
            value={cost}
            onChange={(e) => setCost(e.target.value)}
          />
        </label>
        <button type="submit" disabled={isPending}>
          계산
        </button>
        <span aria-live="polite">{isPending ? "계산하는 중…" : data && "계산을 마쳤습니다"}</span>
      </form>
      {error && <p role="alert">{errorMessage(error, "백테스트를 계산하지 못했습니다")}</p>}
      {data && !sameMethod && (
        <p>
          아래는 {methodLabel(data.formula.name)}의 결과입니다. {method.label} 결과를 보려면 다시
          계산하세요.
        </p>
      )}
      {data && sameMethod && JSON.stringify(variables) !== JSON.stringify(request) && (
        <p>
          기간·비용이나 {method.label} 설정이 바뀌었습니다. 아래는 바꾸기 전의 결과이니 다시
          계산하세요.
        </p>
      )}
      {data && <Result result={data} precision={precision} />}
    </section>
  );
}

function Result({ result, precision }: { result: Backtest; precision: number }) {
  const { summary, missing, formula } = result;
  if (!summary) return <p>계산한 기간에 시세가 없습니다. 기간을 바꿔 보세요</p>;
  const trades = latestFirst(result);
  const label = methodLabel(formula.name);
  const splits = formula.name === "split_buy";
  return (
    <>
      <p>
        {summary.first_date} ~ {summary.last_date} · 일봉 {summary.bars}개 · {rulesText(result)}
      </p>
      <Comparison label={label} summary={summary} />
      <p>{comparisonText(summary)}</p>
      <AnyDayComparison label={label} summary={summary} />
      <TradeStats summary={summary} />
      {notices(result, summary).map((text) => (
        <p key={text}>{text}</p>
      ))}
      {missing.length > 0 && <p>{missingText(missing, "백테스트 계산")}</p>}
      {trades.length > 0 && (
        <details>
          <summary>거래 목록 {trades.length}건</summary>
          <div className="scroll" role="region" aria-label="거래 목록" tabIndex={0}>
            <TradeTable trades={trades} precision={precision} splits={splits} />
          </div>
        </details>
      )}
      <p>
        <small>
          과거 결과이며 앞으로의 수익을 보장하지 않습니다. 투자 권유가 아닙니다.{" "}
          {splits
            ? "가격이 지정가에 닿으면 모두 체결된 것으로 봅니다. 수익률은 준비한 돈 전체를 기준으로 합니다. 1차만 산 거래는 가격이 오른 폭보다 수익률이 작습니다."
            : "전날 나온 매수가에 닿으면 가진 돈 전부로 그 가격에 산 것으로 봅니다(시가부터 매수가를 지났으면 시가). 돌파와 과매도 반등은 시가가 이미 목표가 이상인 날에는 사지 않습니다. 산 뒤에는 그때의 손절가와 목표가를 바꾸지 않습니다."}{" "}
          매수 가격은 {formulaText(formula)} 로 계산했습니다.
        </small>
      </p>
    </>
  );
}

function Comparison({ label, summary: { strategy, hold } }: { label: string; summary: Summary }) {
  return (
    <table aria-label="단순 보유와 비교">
      <thead>
        <tr>
          <th scope="col">구분</th>
          <th scope="col">{label}</th>
          <th scope="col">단순 보유</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <th scope="row">누적 수익률</th>
          <td>{signedPercent(strategy.total_return)}</td>
          <td>{signedPercent(hold.total_return)}</td>
        </tr>
        <tr>
          <th scope="row">최대 낙폭</th>
          <td>{formatPercent(strategy.max_drawdown)}</td>
          <td>{formatPercent(hold.max_drawdown)}</td>
        </tr>
      </tbody>
    </table>
  );
}

/** 매수 시점만 다른 상대와 견준다. 보유한 날이 적은 방식은 단순 보유와의 차이로 규칙을 평가할 수 없다(ADR 0024 5항) */
function AnyDayComparison({ label, summary }: { label: string; summary: Summary }) {
  const { any_day, average_return, trade_count } = summary;
  if (!any_day) return null;
  const average = (value: number | null) =>
    value === null ? "–" : signedPercent(value, "%", AVERAGE_DIGITS);
  const text = anyDayText(summary);
  return (
    <>
      <table aria-label="아무 날이나 샀을 때와 비교">
        <thead>
          <tr>
            <th scope="col">구분</th>
            <th scope="col">{label}</th>
            <th scope="col">아무 날이나</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">거래당 평균 수익률</th>
            <td>{average(average_return)}</td>
            <td>{average(any_day.average_return)}</td>
          </tr>
          <tr>
            <th scope="row">끝난 거래</th>
            <td>{trade_count}번</td>
            <td>{any_day.trade_count}번</td>
          </tr>
        </tbody>
      </table>
      <p>
        {text && `${text} `}&ldquo;아무 날이나&rdquo;는 고른 방식과 따로, 팔고 나면 다음 날 시가에
        바로 다시 사는 것을 되풀이한 결과입니다. 손절·익절 폭과 비용은 같습니다. 차이가 작거나
        거래가 적으면 우연일 수 있습니다.
      </p>
    </>
  );
}

/** 끝난 거래의 통계. 승률만 보면 좋아 보이므로 평균 이익·손실을 붙여 둔다 */
function TradeStats({ summary: s }: { summary: Summary }) {
  const rate = (value: number | null, format: (v: number) => string) =>
    value === null ? "–" : format(value);
  const stats = [
    ["끝난 거래", `${s.trade_count}번`],
    ["승률", rate(s.win_rate, formatPercent)],
    ["평균 이익", rate(s.average_win, signedPercent)],
    ["평균 손실", rate(s.average_loss, signedPercent)],
    ["평균 보유", rate(s.average_bars_held, (v) => `${v.toFixed(1)}봉`)],
    ["보유한 날의 비율", formatPercent(s.exposure)],
  ] as const;
  return (
    <table aria-label="거래 통계">
      <tbody>
        {stats.map(([label, value]) => (
          <tr key={label}>
            <th scope="row">{label}</th>
            <td>{value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function TradeTable({
  trades,
  precision,
  splits,
}: {
  trades: readonly Trade[];
  precision: number;
  splits: boolean;
}) {
  return (
    <table aria-label="거래 목록">
      <thead>
        <tr>
          <th scope="col">매수</th>
          <th scope="col">매도</th>
          <th scope="col">사유</th>
          <th scope="col">수익률</th>
          <th scope="col">보유</th>
        </tr>
      </thead>
      <tbody>
        {trades.map((trade) => (
          <tr key={trade.fills[0]?.t}>
            <td>
              {trade.fills.map((f) => (
                <div key={f.step}>
                  {f.t} {splits && `${f.step}차 `}
                  {formatPrice(f.price, precision)}
                </div>
              ))}
            </td>
            <td>
              {trade.end_date} {formatPrice(trade.end_price, precision)}
              {!trade.reason && " (종가 평가)"}
            </td>
            <td>{reasonText(trade.reason)}</td>
            <td>{signedPercent(trade.return_rate)}</td>
            <td>{trade.bars_held}봉</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
