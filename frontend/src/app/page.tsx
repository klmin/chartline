import Link from "next/link";

import { EarningsSchedule } from "./earnings-schedule";
import { FedRates } from "./fed-rates";
import { Holdings } from "./holdings";
import { MarketOverview } from "./market-overview";
import { MarketSentiment } from "./market-sentiment";
import { Sales } from "./sales";
import { Watchlist } from "./watchlist";

export default function Home() {
  return (
    <main className="home">
      <h1 className="visually-hidden">시황</h1>
      <Watchlist />
      <EarningsSchedule />
      <Holdings />
      <Sales />
      <Link href="/ranking" className="button ranking-link">
        거래량·거래대금·시가총액 순위 보기
      </Link>
      <MarketOverview />
      <div className="aside">
        <MarketSentiment />
        <FedRates />
      </div>
    </main>
  );
}
