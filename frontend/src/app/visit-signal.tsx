"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { Suspense, useEffect } from "react";

import { sendVisit } from "@/lib/visits";

/** 화면을 열거나 옮길 때, 차트에서 종목을 바꿀 때 알린다. 관리자 화면은 보내지 않고, 종목 화면(/stocks/*)은 코드를 아는 그 화면이 보낸다 */
function Signal() {
  const path = usePathname();
  const code = useSearchParams().get("code");
  const symbol = path === "/chart" ? code : null;
  useEffect(() => {
    if (!/^\/(admin|stocks\/)/.test(path)) sendVisit(path, symbol);
  }, [path, symbol]);
  return null;
}

export function VisitSignal() {
  // 정적 빌드에서는 주소의 쿼리를 모른다
  return (
    <Suspense>
      <Signal />
    </Suspense>
  );
}
