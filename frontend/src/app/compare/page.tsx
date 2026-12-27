import { Suspense } from "react";

import { CompareView } from "./compare-view";

export default function ComparePage() {
  return (
    <main>
      <Suspense fallback={<p>불러오는 중…</p>}>
        <CompareView />
      </Suspense>
    </main>
  );
}
