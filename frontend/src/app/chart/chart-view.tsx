"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";

/** 정적 내보내기라 종목은 경로가 아니라 쿼리(?code=)로 받는다(ADR 0006). 차트는 2단계에서 그린다. */
export function ChartView() {
  const code = useSearchParams().get("code");
  return (
    <>
      <p>
        <Link href="/">← 검색</Link>
      </p>
      <h1>{code ?? "종목을 고르세요"}</h1>
      {code && <p>차트는 준비 중입니다.</p>}
    </>
  );
}
