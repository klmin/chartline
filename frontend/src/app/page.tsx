import { MarketOverview } from "./market-overview";
import { SymbolSearch } from "./symbol-search";
import { Watchlist } from "./watchlist";

export default function Home() {
  return (
    <main>
      <h1>chartline</h1>
      <SymbolSearch />
      <Watchlist />
      <MarketOverview />
    </main>
  );
}
