"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { quoteQueries } from "@/lib/api/quotes";
import {
  currencyOf,
  dayChange,
  type Holdings as Items,
  holdings,
  moneyText,
  profit,
  removeHolding,
  totals,
  unitPriceText,
  yearDividends,
} from "@/lib/holdings";
import { useStoredValue } from "@/lib/hooks/use-stored-value";

import { Gain } from "./gain";
import { SymbolName } from "./symbol-name";

/** 가진 종목의 평가금액과 손익. 적은 것이 없으면 칸을 두지 않는다. 적고 고치는 것은 종목 차트에서 한다 */
export function Holdings() {
  const { value: items } = useStoredValue(holdings);
  return items && items.length > 0 ? <Table items={items} /> : null;
}

const shareText = (share: number) => `${(share * 100).toFixed(1)}%`;

function Table({ items }: { items: Items }) {
  const codes = items.map(({ code }) => code).toSorted();
  const { data, error, errorUpdateCount } = useQuery({
    ...quoteQueries.symbols(codes),
    placeholderData: (previous) => previous,
  });
  const { data: trailing, isError: dividendsFailed } = useQuery({
    ...quoteQueries.trailingDividends(codes),
    placeholderData: (previous) => previous,
  });
  const failed = error !== null || (!data && errorUpdateCount > 0);
  const quotes = new Map(
    data?.items.flatMap(({ code, quote }) => (quote ? [[code, quote] as const] : [])),
  );
  const sums = totals(items, quotes);
  const unknown = data ? items.filter(({ code }) => currencyOf(code) && !quotes.has(code)) : [];
  // 코인처럼 배당이 없는 것만 가졌으면 칸을 두지 않는다
  const paying = trailing && items.some(({ code }) => trailing.get(code)) ? trailing : undefined;
  // 시세까지 없는 종목은 아래에서 이미 알린다
  const noDividends = items.filter(({ code }) => trailing?.get(code) === null && quotes.has(code));
  return (
    <section aria-label="보유 종목" className="card holdings">
      <h2>보유 종목</h2>
      {failed && (
        <p role="alert">
          시세를 {data ? "새로 " : ""}받지 못했습니다. 1분마다 다시 시도합니다.
          {data && " 아래는 마지막으로 받은 값입니다."}
        </p>
      )}
      <div className="scroll" role="region" aria-label="보유 종목 표" tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th scope="col">종목</th>
              <th scope="col">수량</th>
              <th scope="col">산 가격</th>
              <th scope="col">현재가</th>
              <th scope="col">
                평가금액 <small>(비중)</small>
              </th>
              <th scope="col">전 거래일 대비</th>
              <th scope="col">손익</th>
              {paying && (
                <th scope="col">
                  1년 배당 <small>(수익률)</small>
                </th>
              )}
              <td />
            </tr>
          </thead>
          <tbody>
            {items.map((item) => {
              const { code, name, quantity, price } = item;
              const quote = quotes.get(code);
              const result = quote && profit(item, quote.price);
              const day = quote && dayChange(item, quote);
              const total = sums.find(({ unit }) => unit === currencyOf(code)?.unit);
              return (
                <tr key={code}>
                  <th scope="row">
                    <Link href={{ pathname: "/chart", query: { code } }}>
                      <SymbolName code={code} name={name} />
                    </Link>
                  </th>
                  <td>{quantity.toLocaleString("ko-KR", { maximumFractionDigits: 8 })}</td>
                  <td>{unitPriceText(code, price)}</td>
                  <td>{quote ? unitPriceText(code, quote.price) : "–"}</td>
                  <td>
                    {result ? moneyText(code, result.value) : "–"}
                    {result && total && total.value > 0 && (
                      <small> ({shareText(result.value / total.value)})</small>
                    )}
                  </td>
                  <td>{day ? <Gain code={code} {...day} /> : "–"}</td>
                  <td>{result ? <Gain code={code} {...result} /> : "–"}</td>
                  {paying && (
                    <DividendCell
                      code={code}
                      dividends={yearDividends([item], paying, result?.value)}
                    />
                  )}
                  <td>
                    {/* 상장폐지되면 차트가 열리지 않아 여기서도 지울 수 있어야 한다 */}
                    <button
                      type="button"
                      aria-label={`${name} 보유에서 지우기`}
                      onClick={() => holdings.update((all) => removeHolding(all, code))}
                    >
                      ×
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
          <tfoot>
            {sums.map(({ unit, code, value, gain, ratio, day }) => (
              <tr key={unit}>
                <th scope="row">{unit} 합계</th>
                <td colSpan={3} />
                <td>{moneyText(code, value)}</td>
                <td>{day ? <Gain code={code} {...day} /> : "–"}</td>
                <td>
                  <Gain code={code} gain={gain} ratio={ratio} />
                </td>
                {paying && (
                  <DividendCell
                    code={code}
                    dividends={yearDividends(
                      items.filter((item) => currencyOf(item.code)?.unit === unit),
                      paying,
                      value,
                    )}
                  />
                )}
                <td />
              </tr>
            ))}
          </tfoot>
        </table>
      </div>
      {unknown.length > 0 && (
        <p>
          시세가 없는 종목({unknown.map(({ name }) => name).join(", ")})이 있어 그 통화의 합계를
          내지 않았습니다.
        </p>
      )}
      {dividendsFailed && !trailing && <p>1년 배당을 받지 못했습니다. 5분 뒤 다시 시도합니다.</p>}
      {noDividends.length > 0 && (
        <p>1년 배당을 알 수 없는 종목: {noDividends.map(({ name }) => name).join(", ")}</p>
      )}
      <p className="muted">
        수량과 가격은 종목 차트의 &quot;보유&quot;에서 고칩니다. 합계와 비중은 통화마다 따로 내고
        환율은 반영하지 않습니다. 전 거래일 대비는 오늘 산 것도 어제부터 가진 것으로 셉니다. 손익에
        수수료·세금·배당은 넣지 않습니다.
        {paying &&
          " 1년 배당은 최근 1년의 한 주 배당금에 지금 수량을 곱한 세전 금액입니다. 앞으로도 같은 금액을 준다는 뜻이 아닙니다."}
      </p>
    </section>
  );
}

function DividendCell({
  code,
  dividends,
}: {
  code: string;
  dividends: ReturnType<typeof yearDividends>;
}) {
  if (!dividends) return <td>–</td>;
  const { amount, ratio } = dividends;
  if (amount === 0) return <td>없음</td>;
  return (
    <td>
      {moneyText(code, amount)}
      {ratio !== null && <small> ({(ratio * 100).toFixed(2)}%)</small>}
    </td>
  );
}
