import type { Metadata } from "next";

import { ReportReview } from "./report-review";

// 내용은 관리자에게만 주는 API 가 지킨다(ADR 0045)
export const metadata: Metadata = { robots: { index: false, follow: false } };

export default function AdminCommunityPage() {
  return <ReportReview />;
}
