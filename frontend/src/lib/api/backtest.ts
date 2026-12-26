import type { components } from "@/lib/api/generated/schema";

import type { DateRange } from "./chart";
import { apiGet } from "./client";

export type Backtest = components["schemas"]["Backtest"];

/** formula: 계산식 등록 이름(split_buy, pullback …). cost: 살 때와 팔 때 각각의 비용 비율(0.0015 = 0.15%). params: 바꾼 계산식 파라미터("steps:4") */
export function getBacktest(
  code: string,
  query: DateRange & { formula: string; cost: number; params?: string },
): Promise<Backtest> {
  return apiGet<Backtest>(`/api/symbols/${encodeURIComponent(code)}/backtest`, query);
}
