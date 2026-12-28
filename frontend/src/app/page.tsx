import { Holdings } from "./holdings";
import { MarketOverview } from "./market-overview";
import { MarketSentiment } from "./market-sentiment";
import { Watchlist } from "./watchlist";

export default function Home() {
  return (
    <main className="home">
      <h1 className="visually-hidden">시황</h1>
      <Watchlist />
      <Holdings />
      <MarketOverview />
      <MarketSentiment />
    </main>
  );
}
