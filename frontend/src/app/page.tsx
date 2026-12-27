import Link from "next/link";

import { MarketOverview } from "./market-overview";
import { MarketSentiment } from "./market-sentiment";
import { SymbolSearch } from "./symbol-search";
import { ThemeButton } from "./theme-button";
import { Watchlist } from "./watchlist";

export default function Home() {
  return (
    <main className="home">
      <header>
        <h1>chartline</h1>
        <Link href="/compare">종목 비교</Link>
        <ThemeButton />
      </header>
      <SymbolSearch />
      <Watchlist />
      <MarketOverview />
      <MarketSentiment />
    </main>
  );
}
