import { pageMetadata } from "@/lib/site";

import { OutsideLinks } from "../outside-links";
import { RiskCharts } from "./risk-charts";

export const metadata = pageMetadata("/risk");

const LINKS = [
  {
    name: "CNN 공포탐욕지수",
    href: "https://edition.cnn.com/markets/fear-and-greed",
    meaning: "투자 심리를 0(공포)~100(탐욕)으로 나타냅니다. 시황 탭의 시장 심리와 다른 지표입니다.",
  },
  {
    name: "Cboe 풋콜 비율",
    href: "https://www.cboe.com/us/options/market_statistics/daily/",
    meaning:
      "내릴 때 버는 옵션(풋)을 오를 때 버는 옵션(콜)으로 나눈 거래량. 클수록 조심스럽습니다.",
  },
];

export default function RiskPage() {
  return (
    <main className="home">
      <h1 className="visually-hidden">위험 지표</h1>
      <RiskCharts />
      <OutsideLinks links={LINKS} />
    </main>
  );
}
