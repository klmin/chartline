import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { errorMessage } from "@/lib/api/error-message";
import { type MonthlyReturns as Data, monthlyQueries } from "@/lib/api/monthly";
import { signedPercent } from "@/lib/backtest";
import { TREND_COLORS } from "@/lib/market-overview";
import { cssColor } from "@/lib/theme";

import { InfoTitle } from "../info";

const SHOWN_YEARS = 10;
const FULL_COLOR = 0.2; // 이만큼 오르내리면 가장 진하다
const MAX_SHARE = 45; // 배경에 섞는 비율(%). 더 진하면 글자가 읽히지 않는다

/** 기간별 수익률과 연도별·월별 수익률. 계산은 서버가 한다 */
export function MonthlyReturns({ code, to }: { code: string; to: string }) {
  const { data, error } = useQuery(monthlyQueries.returns(code, to));
  const [all, setAll] = useState(false);
  const years = data?.years ?? [];
  const oldest = years.at(-1)?.year;
  return (
    <section aria-label="수익률" className="card monthly">
      <h2>수익률</h2>
      {error ? (
        <p role="alert">{errorMessage(error, "수익률을 불러오지 못했습니다")}</p>
      ) : !data ? (
        <p>불러오는 중…</p>
      ) : years.length === 0 ? (
        <p>두 달 이상의 시세가 있어야 계산할 수 있습니다.</p>
      ) : (
        <>
          <Periods periods={data.periods} />
          <InfoTitle title="월별 수익률(%)" level="h3">
            앞 달 마지막 종가 대비이고 수정주가 기준입니다. 평균과 오른 해는 {oldest}년부터 끝난
            달만 모은 것입니다. 해마다 값이 하나뿐이라 표본이 적고, 앞으로도 그렇다는 뜻이 아닙니다.
          </InfoTitle>
          {data.ongoing && <p className="muted">기울인 값은 {data.ongoing} 까지의 값입니다.</p>}
          <div className="scroll" role="region" aria-label="월별 수익률 표" tabIndex={0}>
            <table>
              <thead>
                <tr>
                  <th scope="col">연도</th>
                  {data.summary.map((_, i) => (
                    <th key={i} scope="col">
                      {i + 1}월
                    </th>
                  ))}
                  <th scope="col">연간</th>
                </tr>
              </thead>
              <tbody>
                {(all ? years : years.slice(0, SHOWN_YEARS)).map(({ year, months, total }) => (
                  <tr key={year}>
                    <th scope="row">{year}</th>
                    {months.map((value, i) => (
                      <Cell key={i} value={value} ongoing={isMonth(data.ongoing, year, i + 1)} />
                    ))}
                    <Cell value={total} ongoing={data.ongoing?.startsWith(`${year}-`)} />
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row">평균</th>
                  {data.summary.map(({ mean }, i) => (
                    <Cell key={i} value={mean} />
                  ))}
                  <td />
                </tr>
                <tr>
                  <th scope="row">오른 해</th>
                  {data.summary.map(({ up_ratio, count }, i) => (
                    <td key={i}>
                      {up_ratio === null ? "–" : `${Math.round(up_ratio * count)}/${count}`}
                    </td>
                  ))}
                  <td />
                </tr>
              </tfoot>
            </table>
          </div>
          {years.length > SHOWN_YEARS && (
            <button type="button" aria-expanded={all} onClick={() => setAll((on) => !on)}>
              {all ? `최근 ${SHOWN_YEARS}년만 보기` : `${oldest}년부터 모두 보기`}
            </button>
          )}
        </>
      )}
    </section>
  );
}

/** 해는 숫자로 적는다. 새해 첫 거래일 전에는 "올해"가 지난해의 값이 된다 */
const periodName = ({ months, base }: Data["periods"][number]) =>
  months === null
    ? `${Number(base?.slice(0, 4)) + 1}년 들어`
    : months < 12
      ? `${months}개월`
      : `${months / 12}년`;

/** 시세가 모자란 기간은 빼고 보인다 */
function Periods({ periods }: { periods: Data["periods"] }) {
  const known = periods.filter(({ total }) => total !== null);
  if (known.length === 0) return null;
  return (
    <>
      <InfoTitle title="기간별 수익률(%)" level="h3">
        마지막 봉에서 그만큼 거슬러 간 날까지의 마지막 종가 대비이고 수정주가 기준입니다. 해는 그
        전해 마지막 종가부터입니다. 적립식은 그날부터 달마다 같은 금액을 샀을 때 넣은 돈 대비
        수익률이고, 수수료는 넣지 않습니다. 최대 낙폭은 기간 안의 고점(종가)에서 가장 크게 내린
        폭입니다.
      </InfoTitle>
      <div className="scroll" role="region" aria-label="기간별 수익률 표" tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th scope="col">기간</th>
              {known.map((period) => (
                <th key={period.months} scope="col" title={`${period.base} 종가부터`}>
                  {periodName(period)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">수익률</th>
              {known.map(({ months, total }) => (
                <Cell key={months} value={total} />
              ))}
            </tr>
            <tr>
              <th scope="row">연평균</th>
              {known.map(({ months, annual }) => (
                <Cell key={months} value={annual} />
              ))}
            </tr>
            <tr>
              <th scope="row">적립식</th>
              {known.map(({ months, monthly_buy }) => (
                <Cell key={months} value={monthly_buy} />
              ))}
            </tr>
            <tr>
              <th scope="row">최대 낙폭</th>
              {known.map(({ months, max_drawdown }) => (
                <td key={months}>{((max_drawdown ?? 0) * 100).toFixed(1)}</td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
    </>
  );
}

const isMonth = (day: string | null, year: number, month: number) =>
  day?.startsWith(`${year}-${String(month).padStart(2, "0")}`) ?? false;

function Cell({ value, ongoing = false }: { value: number | null; ongoing?: boolean }) {
  if (value === null) return <td>–</td>;
  const color = TREND_COLORS[value > 0 ? "up" : "down"]!;
  const share = Math.round(Math.min(Math.abs(value) / FULL_COLOR, 1) * MAX_SHARE);
  return (
    <td
      className={ongoing ? "ongoing" : undefined}
      style={{ background: `color-mix(in srgb, ${cssColor(color)} ${share}%, transparent)` }}
    >
      {signedPercent(value, "")}
    </td>
  );
}
