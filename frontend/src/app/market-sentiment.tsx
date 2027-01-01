"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { overviewQueries, type SentimentMarket } from "@/lib/api/overview";
import { returnText } from "@/lib/compare";

import { InfoTitle } from "./info";

const BANDS = [
  [2, "극단적 공포"],
  [4, "공포"],
  [6, "중립"],
  [8, "탐욕"],
  [Infinity, "극단적 탐욕"],
] as const;

const MARKETS: Record<SentimentMarket, string> = { us: "미국", kr: "한국" };
const KEYS = Object.keys(MARKETS) as SentimentMarket[];

export const bandOf = (score: number) => BANDS.find(([below]) => score < below)?.[1];

/** 반원 눈금. 값은 아래 글로도 적으므로 읽어 주지 않는다 */
function Dial({ score }: { score: number }) {
  return (
    <svg className="dial" viewBox="0 0 200 130" aria-hidden="true">
      <defs>
        <linearGradient id="fear-greed">
          <stop offset="0" stopColor="#1c7ed6" />
          <stop offset="0.5" stopColor="#adb5bd" />
          <stop offset="1" stopColor="#e03131" />
        </linearGradient>
      </defs>
      <path d="M16 100a84 84 0 0 1 168 0" stroke="url(#fear-greed)" />
      <g style={{ transform: `rotate(${score * 18 - 90}deg)` }}>
        <path d="M100 100V34" />
        <circle cx="100" cy="100" r="7" />
      </g>
      <text x="16" y="126">
        0 공포
      </text>
      <text x="184" y="126" textAnchor="end">
        10 탐욕
      </text>
    </svg>
  );
}

/** 시장 심리 게이지(ADR 0029, 0047). 평균에 가려지지 않게 다섯 값을 함께 보인다 */
export function MarketSentiment() {
  const [market, setMarket] = useState<SentimentMarket>("us");
  const { data, error, errorUpdateCount } = useQuery(overviewQueries.sentiment(market));
  const failed = error !== null || (!data && errorUpdateCount > 0);
  return (
    <section aria-label="시장 심리" className="card sentiment">
      <InfoTitle title="시장 심리 (공포~탐욕)">
        <p>
          고른 나라 증시의 분위기를 이 사이트가 직접 계산한 0~10 점입니다. 0 에 가까울수록 불안해서
          파는 사람이 많은 공포, 10 에 가까울수록 더 오를 것으로 보고 사는 사람이 많은 탐욕입니다.
        </p>
        <p>다섯 값마다 최근 1년(252거래일) 중 몇 번째인지를 0~10 점으로 바꾸고 평균합니다.</p>
        <p>두 나라는 재료가 달라 점수의 크기를 서로 견주지 않습니다.</p>
        {data && <p>출처 {data.source}</p>}
      </InfoTitle>
      <div role="group" aria-label="나라" className="segments">
        {KEYS.map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={key === market}
            onClick={() => setMarket(key)}
          >
            {MARKETS[key]}
          </button>
        ))}
      </div>
      {failed && (
        <p role="alert">
          시장 심리를 {data ? "새로 " : ""}계산하지 못했습니다. 10분마다 다시 시도합니다.
        </p>
      )}
      {!data && !failed && <p>불러오는 중…</p>}
      {data && (
        <>
          <Dial score={data.score} />
          <p className="score">
            <strong>{data.score.toFixed(1)}</strong> / 10 {bandOf(data.score)}{" "}
            <small>
              {data.as_of} 종가 기준 · 5거래일 전 {data.week_ago.toFixed(1)} · 21거래일 전{" "}
              {data.month_ago.toFixed(1)}
            </small>
          </p>
          <details open>
            <summary>점수를 이루는 다섯 값</summary>
            <table>
              <thead>
                <tr>
                  <th>항목</th>
                  <th>공포~탐욕</th>
                  <th>점수</th>
                  <th>값</th>
                </tr>
              </thead>
              <tbody>
                {data.factors.map(({ name, basis, value, score }) => (
                  <tr key={name}>
                    <td>
                      {name}
                      <br />
                      <small>{basis}</small>
                    </td>
                    <td>
                      <meter min={0} max={10} value={score} aria-label={name} />
                    </td>
                    <td>{score.toFixed(1)}</td>
                    <td>{returnText(value)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}
      <p>
        <small>
          직접 계산한 참고값이며 매매 신호가 아닙니다. 과거 시험에서 공포에 사고 탐욕에 파는 규칙은
          맞지 않았습니다. CNN 공포·탐욕 지수나 BofA 지표와도 다릅니다.
        </small>
      </p>
      {market === "us" && (
        <p>
          <a href="https://edition.cnn.com/markets/fear-and-greed" target="_blank" rel="noreferrer">
            CNN 공포·탐욕 지수 보기
          </a>
        </p>
      )}
    </section>
  );
}
