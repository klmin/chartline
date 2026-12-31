import { EarningsSchedule } from "./earnings-schedule";
import { FedRates } from "./fed-rates";
import { Holdings } from "./holdings";
import { MarketOverview } from "./market-overview";
import { MarketSentiment } from "./market-sentiment";
import { PerAccount } from "./per-account";
import { Sales } from "./sales";
import { Watchlist } from "./watchlist";

export default function Home() {
  return (
    <main className="home">
      <h1 className="visually-hidden">시황</h1>
      <PerAccount>
        <Watchlist />
        <EarningsSchedule />
        <Holdings />
        <Sales />
      </PerAccount>
      <MarketOverview />
      <div className="aside">
        <MarketSentiment />
        <FedRates />
      </div>
    </main>
  );
}
