import type { Metadata } from "next";
import { Suspense } from "react";

import { ChartView } from "./chart-view";

// 검색 로봇이 종목마다 열면 시세 호출이 늘어 첫 화면만 검색에 내보낸다(ADR 0035)
export const metadata: Metadata = { title: "차트", robots: { index: false } };

export default function ChartPage() {
  return (
    <main>
      <Suspense fallback={<p>불러오는 중…</p>}>
        <ChartView />
      </Suspense>
    </main>
  );
}
