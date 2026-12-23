import { MarketOverview } from "./market-overview";
import { SymbolSearch } from "./symbol-search";

export default function Home() {
  return (
    <main>
      <h1>chartline</h1>
      <SymbolSearch />
      <MarketOverview />
    </main>
  );
}
