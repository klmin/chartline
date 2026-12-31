import Link from "next/link";

import { InfoTitle } from "../info";
import { TradingView } from "../trading-view";

const CHARTS = [
  {
    name: "하이일드 스프레드",
    symbol: "BAMLH0A0HYM2",
    meaning:
      "신용이 낮은 회사채가 국채보다 이자를 몇 %p 더 주는지. 회사가 망할 걱정이 커지면 오릅니다.",
  },
  {
    name: "VIX(변동성)",
    symbol: "VIXCLS",
    meaning: "앞으로 30일 동안 미국 주가가 얼마나 출렁일 것으로 보는지. 불안할수록 오릅니다.",
  },
  {
    name: "미국 10년-2년 금리차",
    symbol: "T10Y2Y",
    meaning:
      "10년 국채 금리에서 2년 금리를 뺀 값(%p). 0 아래로 내려가면(역전) 경기가 나빠질 것으로 보는 사람이 많다는 뜻입니다.",
  },
];

/** 값을 우리가 받지 않는 위험 지표(ADR 0048) */
export function RiskCharts() {
  return (
    <section aria-label="위험 지표" className="card">
      <InfoTitle title="위험 지표">
        <p>최근 1년의 하루 값이고, 보통 하루 늦게 나옵니다. 매매 신호가 아닌 참고값입니다.</p>
        <p>
          위젯의 %는 값이 그 전날보다 바뀐 비율입니다. 스프레드와 금리차가 몇 %p 움직였는지가
          아닙니다.
        </p>
        <p>
          차트는 TradingView 가 직접 보여 줍니다. 그래서 이 화면을 열면 IP 주소가 TradingView 에
          전달됩니다. 출처 FRED(ICE Data Indices, Cboe, 세인트루이스 연준).
        </p>
      </InfoTitle>
      <ul className="risk-charts">
        {CHARTS.map(({ name, symbol, meaning }) => (
          <li key={symbol}>
            <h3>{name}</h3>
            <p className="muted">{meaning}</p>
            <TradingView
              widget={{ kind: "chart", symbol: `FRED:${symbol}` }}
              title={name}
              href={`https://www.tradingview.com/symbols/FRED-${symbol}/`}
            />
          </li>
        ))}
      </ul>
      <p>
        공포와 탐욕을 한 숫자로 보려면 <Link href="/">시황의 시장 심리</Link>를 봅니다. 미국과
        한국을 고를 수 있습니다.
      </p>
    </section>
  );
}
