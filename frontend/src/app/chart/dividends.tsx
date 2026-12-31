import { useQuery } from "@tanstack/react-query";

import { type Dividends as Data, dividendQueries } from "@/lib/api/dividends";
import { errorMessage } from "@/lib/api/error-message";
import { unitPriceText } from "@/lib/holdings";

import { InfoTitle } from "../info";

const SHOWN_YEARS = 10;

/** 한 주에 준 배당금. 계산은 서버가 한다. 배당이 없는 종목에는 칸을 두지 않는다 */
export function Dividends({ code, to }: { code: string; to: string }) {
  const { data, error } = useQuery(dividendQueries.paid(code, to));
  if (!error && !data?.years.length) return null;
  return (
    <section aria-label="배당" className="card dividends">
      <InfoTitle title="배당">
        배당락일 기준이고 세금을 떼기 전입니다. 실제로 받는 날은 더 뒤입니다. 액면분할을 반영한
        금액이고 특별배당도 들어 있습니다. 앞으로도 같은 금액을 준다는 뜻이 아닙니다.
        {data && ` 출처 ${data.source}`}
      </InfoTitle>
      {error ? (
        <p role="alert">{errorMessage(error, "배당을 불러오지 못했습니다")}</p>
      ) : (
        data && <Paid code={code} data={data} />
      )}
    </section>
  );
}

function Paid({ code, data }: { code: string; data: Data }) {
  const { trailing, trailing_count, trailing_yield, last, recent } = data;
  const years = data.years.slice(0, SHOWN_YEARS);
  const most = Math.max(...years.map(({ amount }) => amount));
  return (
    <>
      {!!trailing && (
        <p>
          최근 1년 {trailing_count}번 <strong>{unitPriceText(code, trailing)}</strong>
          {trailing_yield !== null && (
            <>
              , {last} 종가의 <strong>{(trailing_yield * 100).toFixed(2)}%</strong>
            </>
          )}
        </p>
      )}
      {trailing === 0 && <p>최근 1년 동안은 배당이 없습니다.</p>}
      {last && (
        <p className="muted">
          {last.slice(0, 4)}년은 {last} 까지의 합입니다.
        </p>
      )}
      <table>
        <thead>
          <tr>
            <th scope="col">연도</th>
            <th scope="col">한 주 배당금</th>
            <th scope="col">횟수</th>
            <td />
          </tr>
        </thead>
        <tbody>
          {years.map(({ year, amount, count }) => (
            <tr key={year}>
              <th scope="row">{year}</th>
              <td>{count > 0 ? unitPriceText(code, amount) : "–"}</td>
              <td>{count}</td>
              <td className="bar">
                {most > 0 && <i style={{ width: `${(amount / most) * 100}%` }} />}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <details>
        <summary>최근 {recent.length}번</summary>
        <ul>
          {recent.map(({ t, amount }) => (
            <li key={t}>
              {t} {unitPriceText(code, amount)}
            </li>
          ))}
        </ul>
      </details>
    </>
  );
}
