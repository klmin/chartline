"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";

import { type EtfGroup, type EtfGroupKey, usMarketQueries } from "@/lib/api/us-market";
import { returnText } from "@/lib/compare";
import { timeText } from "@/lib/market-overview";

import { RateText } from "./rate-text";

/** 순서대로 단추가 된다. ETF 목록은 서버의 etfs.py 에 있다 */
const GROUPS: Record<EtfGroupKey, { label: string; note: string }> = {
  sector: {
    label: "업종",
    note: "미국 S&P 500 을 나눈 11개 업종을 하나씩 따르는 ETF 입니다. 더 좁은 분야는 세부 업종에 있습니다.",
  },
  industry: {
    label: "세부 업종",
    note: "반도체, 바이오, 은행처럼 업종 안의 한 분야를 담는 ETF 입니다.",
  },
  theme: {
    label: "테마",
    note: "AI, 우주, 전력망처럼 여러 업종에 걸친 주제를 담는 ETF 입니다. NASA 는 운용사 Tema 의 ETF 코드이고 미국 항공우주국과 관계없습니다.",
  },
  index: {
    label: "지수",
    note: "미국 대표 지수를 따르는 ETF 입니다. 대부분 큰 회사의 비중이 크고, 동일가중은 500개 회사를 같은 비중으로 담아 대형주 몇 개의 영향이 작습니다.",
  },
  dividend: {
    label: "배당",
    note: "고배당은 배당수익률이 높고 꾸준히 배당한 회사, 배당성장은 배당을 해마다 늘려 온 회사를 담습니다. 커버드콜은 옵션을 팔아 다달이 나누는 대신 크게 오를 때 덜 오릅니다.",
  },
  bond: {
    label: "채권",
    note: "미국 채권 ETF 입니다. 금리가 오르면 값이 내리고, 만기가 길수록 크게 움직입니다. 하이일드는 신용등급이 낮은 회사의 채권입니다.",
  },
  commodity: {
    label: "원자재",
    note: "금, 은, 백금은 실물을, 구리와 원유, 천연가스, 농산물은 선물을, 금광과 구리광산은 캐는 회사의 주식을 담습니다. 선물은 달마다 갈아타는 비용이 있어 오래 두면 현물 가격과 벌어집니다.",
  },
  country: {
    label: "나라",
    note: "미국에 상장된 ETF 라 달러로 잰 등락입니다. 환율도 들어 있습니다.",
  },
  domestic: { label: "국내", note: "국내에 상장된 업종·테마 ETF 입니다." },
};
const KEYS = Object.keys(GROUPS) as EtfGroupKey[];
const BASES: Record<string, string> = {
  SPY: "S&P 500 ETF(SPY)",
  "069500.KS": "코스피 200 ETF(KODEX 200)",
};

/** 대표 ETF 표(ADR 0039). 고른 묶음만 받고, 고른 것은 주소에 남겨 차트에서 돌아와도 그대로다 */
export function MarketEtfs() {
  const path = usePathname();
  const asked = useSearchParams().get("etf");
  const group = KEYS.find((key) => key === asked) ?? "sector";
  const { data, error, errorUpdateCount } = useQuery(usMarketQueries.etfs(group));
  const failed = error !== null || (!data && errorUpdateCount > 0);
  return (
    <section aria-label="대표 ETF" className="card us-market">
      <h2>대표 ETF</h2>
      <div role="group" aria-label="묶음" className="groups">
        {KEYS.map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={key === group}
            onClick={() => window.history.replaceState(null, "", `${path}?etf=${key}`)}
          >
            {GROUPS[key].label}
          </button>
        ))}
      </div>
      <p>{GROUPS[group].note}</p>
      {failed && (
        <p role="alert">
          ETF 시세를 {data ? "새로 " : ""}받지 못했습니다. 1분마다 다시 시도합니다.
          {data && " 아래는 마지막으로 받은 값입니다."}
        </p>
      )}
      {!data && !failed && <p>불러오는 중…</p>}
      {data && <EtfTable {...data} />}
      <p>
        <small>
          참고값이며 매매 신호나 추천이 아닙니다. 야후의 비공식 시세라 늦거나 틀릴 수 있습니다.
        </small>
      </p>
    </section>
  );
}

function EtfTable({ base, base_change_rate, as_of, quoted_at, pending, items }: EtfGroup) {
  const missing = items.some((item) => !item.as_of);
  const against = base && BASES[base];
  const name = against ? "상대" : "수익률";
  return (
    <>
      {missing && (
        <p role="status">
          {pending
            ? "최근 흐름을 받고 있습니다…"
            : "일부 ETF 의 흐름을 받지 못했습니다. 몇 분 뒤 다시 시도합니다."}
        </p>
      )}
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>ETF</th>
              <th>등락</th>
              <th>20일 {name}</th>
              <th>60일 {name}</th>
              <th className="rsi">RSI</th>
              <th>50일선 거리</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.code}>
                <th scope="row">
                  <Link href={{ pathname: "/chart", query: { code: item.code } }}>{item.name}</Link>{" "}
                  <small>
                    {item.code.replace(".KS", "")}
                    {item.as_of && item.as_of !== as_of && ` (${item.as_of} 까지)`}
                  </small>
                </th>
                {[item.change_rate, item.return_20, item.return_60].map((value, i) => (
                  <td key={i}>
                    <RateText value={value} />
                  </td>
                ))}
                <td className="rsi">{item.rsi?.toFixed(0) ?? "–"}</td>
                <td>
                  <RateText value={item.from_average} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        <small>
          모두 <b>ETF</b> 의 값입니다. <b>등락</b>은 전 거래일 종가 대비
          {quoted_at && ` (${timeText(quoted_at)} 값)`}
          {against &&
            base_change_rate !== null &&
            `, 같은 때 ${against}는 ${returnText(base_change_rate)}`}
          {as_of && `. 나머지는 ${as_of} 종가까지로 계산합니다`}.
        </small>
      </p>
      <details>
        <summary>읽는 법</summary>
        <ul>
          <li>
            {against ? (
              <>
                <b>20일 상대, 60일 상대</b>: 그 거래일 동안의 수익률에서 {against}의 수익률을 뺀 값.
                +면 시장보다 더 올랐거나 덜 내렸습니다. 20일이 높은 순입니다
              </>
            ) : (
              <>
                <b>20일 수익률, 60일 수익률</b>: 그 거래일 동안 오르내린 비율. 시장과 견주지 않은
                값입니다. 20일이 높은 순입니다
              </>
            )}
          </li>
          <li>
            <b>RSI</b>: 최근 14일의 오름폭과 내림폭을 견준 0~100 의 값. 70 이상이면 많이 오른 상태,
            30 이하면 많이 내린 상태로 봅니다
          </li>
          <li>
            <b>50일선 거리</b>: 최근 50일 평균 가격보다 얼마나 위(+)나 아래(-)에 있는지
          </li>
          <li>
            등락을 뺀 값은 배당까지 넣은 가격으로 계산해, 배당을 뺀 곳에서 보는 값과 조금 다릅니다
          </li>
        </ul>
      </details>
    </>
  );
}
