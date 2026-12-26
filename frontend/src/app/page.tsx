import { MarketOverview } from "./market-overview";
import { SymbolSearch } from "./symbol-search";
import { ThemeButton } from "./theme-button";
import { Watchlist } from "./watchlist";

export default function Home() {
  return (
    <main className="home">
      <header>
        <h1>chartline</h1>
        <ThemeButton />
      </header>
      <SymbolSearch />
      <Watchlist />
      <MarketOverview />
    </main>
  );
}
