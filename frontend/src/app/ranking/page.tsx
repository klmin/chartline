import { Suspense } from "react";

import { pageMetadata } from "@/lib/site";

import { MarketRanking } from "../market-ranking";

export const metadata = pageMetadata("/ranking");

export default function RankingPage() {
  return (
    <main className="home ranking">
      <h1 className="visually-hidden">순위</h1>
      <Suspense>
        <MarketRanking />
      </Suspense>
    </main>
  );
}
