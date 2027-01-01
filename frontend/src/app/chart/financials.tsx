import { useQuery } from "@tanstack/react-query";

import { ApiError } from "@/lib/api/client";
import { type Financials as Data, feedQueries } from "@/lib/api/feeds";
import { growthText, periodText, ratioItems } from "@/lib/financials";
import { TREND_COLORS } from "@/lib/market-overview";
import { amountText } from "@/lib/ranking";
import { countryOf } from "@/lib/symbol-name";
import { cssColor } from "@/lib/theme";

import { InfoTitle } from "../info";

const COLUMNS = [
  { key: "revenue", name: "매출" },
  { key: "operating", name: "영업이익" },
  { key: "net", name: "순이익" },
] as const;

/** 국내 회사의 실적(ADR 0054). 서버에 키가 없거나 보고서를 내지 않는 종목이면 자리를 만들지 않는다 */
export function Financials({ code }: { code: string }) {
  const { data: info } = useQuery(feedQueries.info);
  const enabled = !!info?.filings && countryOf(code) === "KR";
  const { data, error, isFetching, refetch } = useQuery({
    ...feedQueries.financials(code),
    enabled,
  });
  if (!enabled || data === null) return null;
  return (
    <section aria-label="실적" className="card financials">
      <InfoTitle title="실적">
        정기보고서의 매출, 영업이익, 순이익입니다. 아래의 작은 글자는 1년 전 같은 기간과 견준
        것입니다. 순이익은 자회사의 다른 주주 몫을 뺀 값이고, PER 과 ROE 는 최근 12개월 순이익으로,
        PER 과 PBR 은 우선주까지 더한 시가총액으로 계산해 다른 곳과 조금 다를 수 있습니다. 은행과
        보험은 매출이 없을 수 있습니다. 연도와 분기는 회사의 회계연도입니다.
      </InfoTitle>
      {data ? (
        <Report data={data} />
      ) : error && !isFetching ? (
        <p role="alert">
          {error instanceof ApiError && error.status === 429
            ? "오늘은 실적을 더 받을 수 없습니다. 내일 다시 열어 보세요."
            : "실적을 받지 못했습니다."}{" "}
          <button type="button" onClick={() => void refetch()}>
            다시 시도
          </button>
        </p>
      ) : (
        <p>불러오는 중…</p>
      )}
    </section>
  );
}

function Report({ data }: { data: Data }) {
  const { latest, years, currency, price_day } = data;
  const periods = latest ? [latest, ...years] : years;
  const ratios = ratioItems(data);
  const amount = (value: number) =>
    currency === "KRW" || currency === "USD"
      ? amountText(value, currency)
      : `${value.toLocaleString("ko-KR")} ${currency}`;
  return (
    <>
      {ratios.length > 0 && (
        <dl>
          {ratios.map(({ name, value }) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      )}
      <table>
        <thead>
          <tr>
            <th scope="col">기간</th>
            {COLUMNS.map(({ key, name }) => (
              <th key={key} scope="col">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {periods.map((period) => (
            <tr key={`${period.year}-${period.kind}`}>
              <th scope="row">{periodText(period)}</th>
              {COLUMNS.map(({ key }) => (
                <Cell
                  key={key}
                  text={period.results[key] === null ? undefined : amount(period.results[key])}
                  growth={period.growth[key]}
                />
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted">
        <a href={data.url} target="_blank" rel="noreferrer">
          보고서 원문
        </a>{" "}
        · 출처 {data.source}
        {price_day && ` · 주가 ${price_day}`}
        {!data.consolidated && " · 자회사를 합치지 않은 값"}
        {currency === "KRW" && !price_day && " · 시가총액을 받지 못해 PER 과 PBR 은 뺐습니다"}
      </p>
    </>
  );
}

function Cell({ text = "–", growth }: { text?: string; growth: number | null }) {
  const color = growth ? TREND_COLORS[growth > 0 ? "up" : "down"] : undefined;
  return (
    <td>
      {text}
      {growth !== null && (
        <small style={{ color: color && cssColor(color) }}>{growthText(growth)}</small>
      )}
    </td>
  );
}
