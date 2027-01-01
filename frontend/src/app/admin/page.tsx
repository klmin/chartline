import type { Metadata } from "next";

import { VisitReport } from "./visit-report";

// 이 화면은 누구나 받을 수 있다. 내용은 관리자에게만 주는 API 가 지킨다(ADR 0045)
export const metadata: Metadata = { robots: { index: false, follow: false } };

export default function AdminPage() {
  return <VisitReport />;
}
