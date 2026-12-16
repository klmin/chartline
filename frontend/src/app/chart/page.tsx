import { Suspense } from "react";

import { ChartView } from "./chart-view";

export default function ChartPage() {
  return (
    <main>
      <Suspense fallback={<p>불러오는 중…</p>}>
        <ChartView />
      </Suspense>
    </main>
  );
}
