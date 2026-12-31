import { EarningsSchedule } from "./earnings-schedule";
import { FedRates } from "./fed-rates";
import { Holdings } from "./holdings";
import { MarketBreadth } from "./market-breadth";
import { MarketOverview } from "./market-overview";
import { MarketSectors } from "./market-sectors";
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
      <MarketOverview />
      <MarketSectors />
      <MarketBreadth />
      <div className="aside">
        <MarketSentiment />
        <FedRates />
      </div>
    </main>
  );
}
