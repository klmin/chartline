import type { Metadata } from "next";
import { Suspense } from "react";

import { CompareView } from "./compare-view";

// 검색 로봇이 종목마다 열면 시세 호출이 늘어 첫 화면만 검색에 내보낸다(ADR 0035)
export const metadata: Metadata = { title: "종목 비교", robots: { index: false } };

export default function ComparePage() {
  return (
    <main>
      <Suspense fallback={<p>불러오는 중…</p>}>
        <CompareView />
      </Suspense>
    </main>
  );
}
