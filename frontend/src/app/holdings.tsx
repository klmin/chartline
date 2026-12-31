"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { quoteQueries } from "@/lib/api/quotes";
import {
  currencyOf,
  dayChange,
  hasDollar,
  type Holdings as Items,
  holdings,
  moneyText,
  profit,
  removeHolding,
  totals,
  toWon,
  unitPriceText,
  WON_PER_DOLLAR,
  wonTotal,
  yearDividends,
} from "@/lib/holdings";
import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { timeText } from "@/lib/market-overview";

import { Gain } from "./gain";
import { InfoTitle } from "./info";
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
  const dollar = hasDollar(items);
  // 보유 종목이 이미 40개일 수 있어 함께 묻지 않는다
  const { data: rates, isError: ratesFailed } = useQuery({
    ...quoteQueries.symbols([WON_PER_DOLLAR]),
    enabled: dollar,
  });
  const rate = dollar ? rates?.items[0]?.quote : undefined;
  const failed = error !== null || (!data && errorUpdateCount > 0);
  const quotes = new Map(
    data?.items.flatMap(({ code, quote }) => (quote ? [[code, quote] as const] : [])),
  );
  const sums = totals(items, quotes);
  const won = rate ? wonTotal(items, sums, rate.price) : null;
  const unknown = data ? items.filter(({ code }) => currencyOf(code) && !quotes.has(code)) : [];
  // 코인처럼 배당이 없는 것만 가졌으면 칸을 두지 않는다
  const paying = trailing && items.some(({ code }) => trailing.get(code)) ? trailing : undefined;
  // 시세까지 없는 종목은 아래에서 이미 알린다
  const noDividends = items.filter(({ code }) => trailing?.get(code) === null && quotes.has(code));
  return (
    <section aria-label="보유 종목" className="card holdings">
      <InfoTitle title="보유 종목">
        수량과 가격은 종목 차트의 &quot;보유&quot;에서 고칩니다. 손익은 통화마다 따로 내고 환율로
        생긴 손익은 넣지 않습니다. 전 거래일 대비는 오늘 산 것도 어제부터 가진 것으로 셉니다. 손익에
        수수료·세금·배당은 넣지 않습니다.
        {paying &&
          " 1년 배당은 최근 1년의 한 주 배당금에 지금 수량을 곱한 세전 금액입니다. 앞으로도 같은 금액을 준다는 뜻이 아닙니다."}
      </InfoTitle>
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
              // 원화로 합쳤으면 모든 종목에서, 아니면 같은 통화 안에서의 비중이다
              const [part, whole] =
                rate && won !== null
                  ? [result && toWon(code, result.value, rate.price), won]
                  : [
                      result?.value,
                      sums.find(({ unit }) => unit === currencyOf(code)?.unit)?.value,
                    ];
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
                    {part != null && whole !== undefined && whole > 0 && (
                      <small> ({shareText(part / whole)})</small>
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
            {won !== null && (
              <tr>
                <th scope="row">원화로 모두</th>
                <td colSpan={3} />
                <td>{moneyText(".KS", won)}</td>
                <td colSpan={paying ? 4 : 3} />
              </tr>
            )}
          </tfoot>
        </table>
      </div>
      {unknown.length > 0 && (
        <p>
          시세가 없는 종목({unknown.map(({ name }) => name).join(", ")})이 있어 그 통화의 합계를
          내지 않았습니다.
        </p>
      )}
      {rate && won !== null && (
        <p>
          1달러 = {rate.price.toLocaleString("ko-KR", { maximumFractionDigits: 2 })}원으로
          합쳤습니다(
          <time dateTime={rate.at}>{timeText(rate.at)}</time>). 비중은 원화로 합친 금액에서 냅니다.
          {items.some(({ code }) => !currencyOf(code)) &&
            " 통화를 알 수 없는 종목은 넣지 않았습니다."}
          {ratesFailed && " 환율을 새로 받지 못해 마지막으로 받은 값을 썼습니다."}
        </p>
      )}
      {dollar && !rate && (rates || ratesFailed) && (
        <p>원/달러 환율을 받지 못해 원화로 합치지 않았습니다. 1분마다 다시 시도합니다.</p>
      )}
      {dividendsFailed && !trailing && <p>1년 배당을 받지 못했습니다. 5분 뒤 다시 시도합니다.</p>}
      {noDividends.length > 0 && (
        <p>1년 배당을 알 수 없는 종목: {noDividends.map(({ name }) => name).join(", ")}</p>
      )}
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
