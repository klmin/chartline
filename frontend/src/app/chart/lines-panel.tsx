import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import type { Candle } from "@/lib/api/chart";
import { formulaQueries } from "@/lib/api/formulas";
import {
  byPriceDesc,
  defaultRef,
  formatPercent,
  formatPrice,
  formulaText,
  LINE_KINDS,
  linesOf,
  lineTitle,
  type LineSetKey,
  type PriceLine,
} from "@/lib/price-lines";

type TableProps = {
  lines: readonly PriceLine[];
  candles: readonly Candle[];
  precision: number;
};

const PANELS: Record<
  LineSetKey,
  { title: string; empty: string; note: string; Table: (props: TableProps) => ReactNode }
> = {
  sr: {
    title: "지지·저항선",
    empty: "조건에 맞는 선이 없습니다(반응 횟수가 모자라거나 봉이 부족합니다).",
    note: "과거 고점·저점에서 계산한 참고값이며 매매 신호가 아닙니다. 가격은 기준 봉까지 묶인 반응의 평균입니다.",
    Table: SupportResistanceTable,
  },
  buy: {
    title: "분할매수 가격",
    empty: "매수 가격을 낼 수 없습니다(봉이 부족하거나 가격 변동이 거의 없는 종목입니다).",
    note: "규칙으로 계산한 참고값이며 투자 권유가 아닙니다. 비중은 금액 기준이고, 평균단가는 그 차수까지 모두 샀을 때의 값입니다. 수수료·세금·호가 단위는 반영하지 않았습니다.",
    Table: SplitBuyTable,
  },
  fib: {
    title: "피보나치 되돌림",
    empty:
      "되돌림을 낼 수 없습니다(봉이 부족하거나, 구간에 0 이하 가격이 있거나, 고점과 저점의 차이가 거의 없거나 같은 날입니다).",
    note: "최근 고점과 저점을 정해진 비율로 나눈 참고값이며 매매 신호가 아닙니다. 선이 여러 개라 가격은 대개 어느 선 가까이에 있습니다. 선에 닿았다는 것만으로 의미를 두지 마세요. 새 고점·저점이 나오면 선을 다시 그리므로, 종가는 늘 구간 안에 있고 돌파했는지는 이 선으로 볼 수 없습니다.",
    Table: FibonacciTable,
  },
};

/** 금액선 묶음 하나의 목록과 계산 근거. 금액선은 참고값이다(AGENTS.md 표시 항목) */
export function LinesPanel({
  set,
  formula,
  lines,
  ...rest
}: { set: LineSetKey; formula: string } & TableProps) {
  const { title, empty, note, Table } = PANELS[set];
  const own = linesOf(lines, formula);
  const basis = own[0];
  return (
    <section aria-label={title}>
      <h2>{title}</h2>
      {basis ? (
        <>
          <p>
            {basis.as_of} 종가까지 확정된 봉 기준(장중인 오늘 봉은 뺀다) · 계산{" "}
            {formulaText(basis.formula)}
          </p>
          <Table lines={own} {...rest} />
        </>
      ) : (
        <p>
          {empty} <DefaultBasis formula={formula} />
        </p>
      )}
      <p>
        <small>{note}</small>
      </p>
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
            <td style={{ color: LINE_KINDS[line.kind].color }}>{LINE_KINDS[line.kind].label}</td>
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
            <th scope="row" style={{ color: LINE_KINDS[line.kind].color }}>
              {lineTitle(line)}
            </th>
            <td>{formatPrice(line.price, precision)}</td>
            <td>{versusClose(line, candles)}</td>
            <td>{line.buy ? formatPercent(line.buy.weight) : "–"}</td>
            <td>{line.buy ? formatPrice(line.buy.average_price, precision) : "–"}</td>
            <td>{buyBasis(line)}</td>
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
      <table>
        <thead>
          <tr>
            <th scope="col">구분</th>
            <th scope="col">가격</th>
            <th scope="col">종가 대비</th>
          </tr>
        </thead>
        <tbody>
          {byPriceDesc(lines).map((line) => (
            <tr key={lineTitle(line)}>
              <th scope="row" style={{ color: LINE_KINDS[line.kind].color }}>
                {lineTitle(line)}
              </th>
              <td>{formatPrice(line.price, precision)}</td>
              <td>{versusClose(line, candles)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

/** 기준 봉 종가 대비. 기준 봉이 화면 기간에 없으면 "–" */
function versusClose(line: PriceLine, candles: readonly Candle[]): string {
  const close = candles.find((c) => c.t === line.as_of)?.c;
  return close ? formatPercent(line.price / close - 1) : "–";
}

function buyBasis(line: PriceLine): string {
  if (line.loss_rate != null) return `모두 샀을 때 손실 ${formatPercent(line.loss_rate)}`;
  return line.buy?.source === "support"
    ? `지지선 반응 ${line.touches}회(${line.first_touch} ~ ${line.last_touch})`
    : "ATR 간격(가까운 지지선 없음)";
}

/** 선이 없어도 어떤 조건으로 계산했는지 보여 준다(응답에 근거가 없어 계산식 목록의 기본값을 쓴다) */
function DefaultBasis({ formula: name }: { formula: string }) {
  const { data } = useQuery({ ...formulaQueries.all() });
  const formula = data?.find((f) => f.name === name);
  return formula && <>계산 {formulaText(defaultRef(formula))}</>;
}
