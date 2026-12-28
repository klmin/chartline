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
  const failed = error !== null || (!data && errorUpdateCount > 0);
  const quotes = new Map(
    data?.items.flatMap(({ code, quote }) => (quote ? [[code, quote] as const] : [])),
  );
  const sums = totals(items, quotes);
  const unknown = data ? items.filter(({ code }) => currencyOf(code) && !quotes.has(code)) : [];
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
      <p className="muted">
        수량과 가격은 종목 차트의 &quot;보유&quot;에서 고칩니다. 합계와 비중은 통화마다 따로 내고
        환율은 반영하지 않습니다. 전 거래일 대비는 오늘 산 것도 어제부터 가진 것으로 셉니다.
        수수료·세금·배당은 넣지 않습니다.
      </p>
    </section>
  );
}
