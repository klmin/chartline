import type { ReactNode } from "react";

import type { Candle } from "@/lib/api/chart";
import { useFormula } from "@/lib/hooks/use-formula";
import {
  byPriceDesc,
  formatPercent,
  formatPrice,
  formulaText,
  type LineParams,
  LINE_KINDS,
  linesOf,
  lineTitle,
  type LineSetKey,
  type PriceLine,
  requestedRef,
} from "@/lib/price-lines";
import { cssColor } from "@/lib/theme";
import { longestShare } from "@/lib/volume-bars";

type TableProps = {
  lines: readonly PriceLine[];
  candles: readonly Candle[];
  precision: number;
};

const TRADE_NOTE =
  "규칙으로 계산한 참고값이며 투자 권유가 아닙니다. 과거 시세로 재 보았을 때 아무 날이나 사는 것보다 낫다는 근거는 찾지 못했습니다.";

const PANELS: Record<
  LineSetKey,
  {
    title: string;
    empty: string;
    /** 선이 없는 까닭이 잘못된 설정이면 empty 대신 보인다 */
    misset?: (params: LineParams) => string | false;
    /** 늘 보이는 안내. 참고값이라는 것과 잰 결과를 적는다 */
    note: string;
    /** 펼쳐 보는 주의할 점 */
    caution: string;
    Table: (props: TableProps) => ReactNode;
  }
> = {
  sr: {
    title: "지지·저항선",
    empty: "조건에 맞는 선이 없습니다(반응 횟수가 모자라거나 봉이 부족합니다).",
    note: "과거 고점·저점에서 계산한 참고값이며 매매 신호가 아닙니다.",
    caution: "가격은 기준 봉까지 묶인 반응의 평균입니다.",
    Table: SupportResistanceTable,
  },
  buy: {
    title: "분할매수 가격",
    empty: "매수 가격을 낼 수 없습니다(봉이 부족하거나 가격 변동이 거의 없는 종목입니다).",
    note: "규칙으로 계산한 참고값이며 투자 권유가 아닙니다.",
    caution:
      "비중은 금액 기준이고, 평균단가는 그 차수까지 모두 샀을 때의 값입니다. 수수료·세금·호가 단위는 반영하지 않았습니다.",
    Table: SplitBuyTable,
  },
  fib: {
    title: "피보나치 되돌림",
    empty:
      "되돌림을 낼 수 없습니다(봉이 부족하거나, 구간에 0 이하 가격이 있거나, 고점과 저점의 차이가 거의 없거나 같은 날입니다).",
    note: "최근 고점과 저점을 정해진 비율로 나눈 참고값이며 매매 신호가 아닙니다.",
    caution:
      "선이 여러 개라 가격은 대개 어느 선 가까이에 있습니다. 선에 닿았다는 것만으로 의미를 두지 마세요. 새 고점·저점이 나오면 선을 다시 그리므로, 종가는 늘 구간 안에 있고 돌파했는지는 이 선으로 볼 수 없습니다.",
    Table: FibonacciTable,
  },
  pivot_week: { title: "피벗 포인트(주)", ...pivotTexts("주") },
  pivot_month: { title: "피벗 포인트(월)", ...pivotTexts("달") },
  vp: {
    title: "매물대",
    empty:
      "매물대를 낼 수 없습니다(봉이나 거래량이 없거나 부족하거나, 구간에 0 이하 가격이 있거나, 가격 변동이 거의 없거나, 거래량이 며칠에 몰려 있는 종목입니다).",
    note: "하루 거래량을 그날의 저가와 고가 사이에 고르게 나눠 어림한 참고값이며 매매 신호가 아닙니다. 과거 시세로 재 보았을 때 근처의 다른 가격보다 지지·저항으로 더 잘 맞는다는 근거는 찾지 못했습니다.",
    caution:
      "막대는 화면에 보이는 기간이 아니라 위에 적힌 계산 기간의 거래입니다. 전체 모양을 보는 용도이고, 막대 하나하나의 길이는 실제와 크게 다를 수 있습니다. 최근 봉으로 날마다 다시 계산하므로 선과 막대가 움직입니다.",
    Table: VolumeProfileTable,
  },
  pullback: {
    title: "눌림목 매수",
    empty:
      "매수가를 내지 않습니다. 상승 추세가 아니거나, 봉이 모자라거나, 구간에 0 이하 가격이 있거나, 가격이 거의 움직이지 않았습니다. 상승 추세는 종가와 짧은 이동평균이 모두 긴 이동평균보다 높고, 긴 이동평균이 오르고 있을 때입니다.",
    misset: ({ fast = 0, slow = Infinity }) =>
      fast >= slow &&
      `짧은 이동평균(fast ${fast})이 긴 이동평균(slow ${slow})보다 짧아야 합니다. 설정을 바꿔 주세요.`,
    note: TRADE_NOTE,
    caution: tradeCaution("이동평균이 움직이므로 가격이 날마다 바뀝니다."),
    Table: TradeTable,
  },
  breakout: {
    title: "돌파 매수",
    empty:
      "매수가를 내지 않습니다. 봉이 모자라거나, 구간에 0 이하 가격이 있거나, 가격이 거의 움직이지 않았습니다.",
    note: TRADE_NOTE,
    caution: tradeCaution(
      "가격이 매수가를 넘기 전에는 사지 않는 방식입니다. 넘었다가 바로 되밀리는 일이 잦으니 거래량을 함께 확인하세요. 시가부터 매수가를 훌쩍 넘어 시작한 날에 사면 손실이 표보다 커질 수 있습니다. 새 최고가가 나오거나 옛 최고가가 기간을 벗어나면 가격이 바뀝니다.",
    ),
    Table: TradeTable,
  },
  oversold: {
    title: "과매도 반등 매수",
    empty:
      "확정된 마지막 봉으로는 과매도가 아닙니다(또는 봉이 모자라거나, 최근 봉에 0 이하 가격이 있거나, 가격이 거의 움직이지 않았습니다). 과매도는 드물어 대부분의 날에는 매수가가 나오지 않습니다.",
    note: TRADE_NOTE,
    caution: tradeCaution(
      "떨어지는 종목을 사는 방식이라 더 떨어질 수 있습니다. 장중에 매수가를 넘어도 종가가 다시 내려오면 RSI는 기준 아래에 남습니다. RSI가 기준 위로 올라오면 선이 사라지므로, 샀다면 손절가와 목표가를 따로 적어 두세요. 장중인 오늘 봉은 빼고 계산하므로 차트의 RSI와 장중에는 다를 수 있습니다.",
    ),
    Table: TradeTable,
  },
};

function tradeCaution(detail: string) {
  return `${detail} 수수료·세금·호가 단위는 반영하지 않았습니다.`;
}

function pivotTexts(unit: "주" | "달") {
  return {
    empty: `피벗 포인트를 낼 수 없습니다(끝난 ${unit}의 봉이 부족하거나, 거래가 오래 멈췄거나, 그 기간에 0 이하 가격이 있거나 가격이 움직이지 않았거나, 주말에도 거래하는 종목입니다).`,
    note: `가장 최근에 끝난 ${unit}의 고가·저가·종가로 계산한 참고값이며 매매 신호가 아닙니다. 과거 시세로 재 보았을 때 근처의 다른 가격보다 지지·저항으로 더 잘 맞는다는 근거는 찾지 못했습니다.`,
    caution: `${unit}의 마지막 평일이 휴장이면 선이 한 거래일 늦게 바뀝니다.`,
    Table: PivotTable,
  };
}

/** 금액선 묶음 하나의 목록과 계산 근거. 금액선은 참고값이다(AGENTS.md 표시 항목) */
export function LinesPanel({
  set,
  formula,
  params,
  lines,
  ...rest
}: { set: LineSetKey; formula: string; params?: LineParams } & TableProps) {
  const { title, note, caution, Table } = PANELS[set];
  const own = linesOf(lines, formula);
  const basis = own[0];
  return (
    <section aria-label={title}>
      <h2>{title}</h2>
      {basis ? (
        <>
          <div className="scroll">
            <Table lines={own} {...rest} />
          </div>
          <p className="muted">
            {basis.as_of} 종가까지 확정된 봉 기준(장중인 오늘 봉은 뺀다) · 계산{" "}
            {formulaText(basis.formula)}
          </p>
        </>
      ) : (
        <p>
          <NoLines set={set} formula={formula} params={params} />
        </p>
      )}
      <p className="muted">{note}</p>
      <details className="muted">
        <summary>주의할 점</summary>
        <p>{caution}</p>
      </details>
    </section>
  );
}

function SupportResistanceTable({ lines, precision }: TableProps) {
  return (
    <table>
      <thead>
        <tr>
          <th scope="col">가격</th>
          <th scope="col">종류</th>
          <th scope="col">반응</th>
          <th scope="col">첫 반응</th>
          <th scope="col">마지막 반응</th>
          <th scope="col">확정</th>
        </tr>
      </thead>
      <tbody>
        {byPriceDesc(lines).map((line) => (
          <tr key={`${line.kind}-${line.price}`}>
            <td>{formatPrice(line.price, precision)}</td>
            <td style={{ color: cssColor(LINE_KINDS[line.kind].color) }}>
              {LINE_KINDS[line.kind].label}
            </td>
            <td>{line.touches}회</td>
            <td>{line.first_touch}</td>
            <td>{line.last_touch}</td>
            <td>{line.valid_from}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function SplitBuyTable({ lines, candles, precision }: TableProps) {
  return (
    <table>
      <thead>
        <tr>
          <th scope="col">구분</th>
          <th scope="col">가격</th>
          <th scope="col">종가 대비</th>
          <th scope="col">비중</th>
          <th scope="col">평균단가</th>
          <th scope="col">근거</th>
        </tr>
      </thead>
      <tbody>
        {byPriceDesc(lines).map((line) => (
          <tr key={lineTitle(line)}>
            <th scope="row" style={{ color: cssColor(LINE_KINDS[line.kind].color) }}>
              {lineTitle(line)}
            </th>
            <td>{formatPrice(line.price, precision)}</td>
            <td>{versusClose(line, candles)}</td>
            <td>{line.buy ? formatPercent(line.buy.weight) : "–"}</td>
            <td>{line.buy ? formatPrice(line.buy.average_price, precision) : "–"}</td>
            <td className="basis">{buyBasis(line)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function FibonacciTable({ lines, candles, precision }: TableProps) {
  const swing = lines[0]?.swing;
  return (
    <>
      {swing && (
        <p>
          {swing.end_price > swing.start_price ? "상승" : "하락"} 구간: {swing.start_date}{" "}
          {formatPrice(swing.start_price, precision)} → {swing.end_date}{" "}
          {formatPrice(swing.end_price, precision)}
        </p>
      )}
      {swing?.truncated && (
        <p>
          시작점이 계산 구간의 첫 봉입니다. 실제 시작은 더 과거일 수 있고 선이 날마다 움직일 수
          있습니다.
        </p>
      )}
      <VersusCloseTable lines={lines} candles={candles} precision={precision} />
    </>
  );
}

function PivotTable({ lines, candles, precision }: TableProps) {
  const pivot = lines[0]?.pivot;
  return (
    <>
      {pivot && (
        <p>
          계산 기간: {pivot.start_date} ~ {pivot.end_date} ({pivot.bars}봉) · 고가{" "}
          {formatPrice(pivot.high, precision)} · 저가 {formatPrice(pivot.low, precision)} · 종가{" "}
          {formatPrice(pivot.close, precision)}
        </p>
      )}
      <VersusCloseTable lines={lines} candles={candles} precision={precision} />
    </>
  );
}

function VolumeProfileTable({ lines, candles, precision }: TableProps) {
  const [line] = lines;
  const longest = longestShare(line);
  return (
    <>
      {line?.profile && (
        <p>
          계산 기간: {line.profile.start_date} ~ {line.as_of} · 매물대 하단~상단에 거래의{" "}
          {formatPercent(line.profile.value_area_share)}
          {longest !== null && ` · 가장 긴 막대는 전체 거래의 ${formatPercent(longest)}`}
        </p>
      )}
      <VersusCloseTable lines={lines} candles={candles} precision={precision} />
    </>
  );
}

function VersusCloseTable({
  lines,
  candles,
  precision,
  basis,
}: TableProps & { basis?: (line: PriceLine) => string }) {
  return (
    <table>
      <thead>
        <tr>
          <th scope="col">구분</th>
          <th scope="col">가격</th>
          <th scope="col">종가 대비</th>
          {basis && <th scope="col">근거</th>}
        </tr>
      </thead>
      <tbody>
        {byPriceDesc(lines).map((line) => (
          <tr key={lineTitle(line)}>
            <th scope="row" style={{ color: cssColor(LINE_KINDS[line.kind].color) }}>
              {lineTitle(line)}
            </th>
            <td>{formatPrice(line.price, precision)}</td>
            <td>{versusClose(line, candles)}</td>
            {basis && <td className="basis">{basis(line)}</td>}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function TradeTable({ lines, candles, precision }: TableProps) {
  return (
    <VersusCloseTable lines={lines} candles={candles} precision={precision} basis={tradeBasis} />
  );
}

const ENTRY_BASIS: Record<
  NonNullable<PriceLine["entry"]>["basis"],
  (period: number, params: LineParams) => string
> = {
  ma: (period) => `${period}일 이동평균`,
  high: (period) => `최근 ${period}일 최고가`,
  rsi: (period, { level }) => `RSI(${period})가 기준(${level})을 다시 넘는 가격`,
};

function tradeBasis({ entry, loss_rate, gain_rate, formula }: PriceLine): string {
  if (loss_rate != null) return `매수가 대비 손실 ${formatPercent(loss_rate)}`;
  if (gain_rate != null) return `매수가 대비 수익 ${formatPercent(gain_rate)}`;
  return entry ? ENTRY_BASIS[entry.basis](entry.period, formula.params) : "–";
}

/** 기준 봉 종가 대비. 기준 봉이 화면 기간에 없으면 "–" */
function versusClose(line: PriceLine, candles: readonly Candle[]): string {
  const close = candles.find((c) => c.t === line.as_of)?.c;
  return close ? formatPercent(line.price / close - 1) : "–";
}

function buyBasis(line: PriceLine): string {
  if (line.loss_rate != null) return `모두 샀을 때 손실 ${formatPercent(line.loss_rate)}`;
  if (line.buy?.source === "support")
    return `지지선 반응 ${line.touches}회(${line.first_touch} ~ ${line.last_touch})`;
  const { gap = 0, max_gap = Infinity } = line.formula.params;
  return gap > max_gap
    ? "ATR 간격(최소 간격 gap 이 최대 간격 max_gap 보다 커 지지선을 쓰지 않음)"
    : "ATR 간격(가까운 지지선 없음)";
}

/** 선이 없어도 이유와 어떤 조건으로 계산했는지 보여 준다(응답에 근거가 없어 계산식 목록과 요청한 값으로 만든다) */
function NoLines({
  set,
  formula: name,
  params,
}: {
  set: LineSetKey;
  formula: string;
  params?: LineParams;
}) {
  const { formula } = useFormula(name);
  const { empty, misset } = PANELS[set];
  const ref = formula && requestedRef(formula, params);
  return (
    <>
      {(ref && misset?.(ref.params)) || empty} {ref && <>계산 {formulaText(ref)}</>}
    </>
  );
}
