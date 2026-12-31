import type { Metadata } from "next";
import { Suspense } from "react";

import { MarketRanking } from "../market-ranking";

// 검색 로봇이 열 때마다 시세를 부르지 않게 첫 화면만 검색에 내보낸다(ADR 0035)
export const metadata: Metadata = { title: "순위", robots: { index: false } };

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
