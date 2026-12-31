import { Suspense } from "react";

import { pageMetadata } from "@/lib/site";

import { Leverage } from "../leverage";
import { MarketBreadth } from "../market-breadth";
import { MarketEtfs } from "../market-etfs";
import { SectorIndexes } from "../sector-indexes";

export const metadata = pageMetadata("/sectors");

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
