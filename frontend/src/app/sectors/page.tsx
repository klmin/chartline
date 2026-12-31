import type { Metadata } from "next";
import { Suspense } from "react";

import { Leverage } from "../leverage";
import { MarketBreadth } from "../market-breadth";
import { MarketEtfs } from "../market-etfs";
import { SectorIndexes } from "../sector-indexes";

export const metadata: Metadata = { title: "업종" };

export default function SectorsPage() {
  return (
    <main className="home sectors">
      <h1 className="visually-hidden">업종</h1>
      <SectorIndexes />
      <Suspense>
        <MarketEtfs />
      </Suspense>
      <Leverage />
      <MarketBreadth />
    </main>
  );
}
