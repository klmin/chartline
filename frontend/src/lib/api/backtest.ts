import type { components } from "@/lib/api/generated/schema";

import type { DateRange } from "./chart";
import { apiGet } from "./client";

export type Backtest = components["schemas"]["Backtest"];

/** cost: 살 때와 팔 때 각각의 비용 비율(0.0015 = 0.15%) */
export function getBacktest(code: string, query: DateRange & { cost: number }): Promise<Backtest> {
  return apiGet<Backtest>(`/api/symbols/${encodeURIComponent(code)}/backtest`, query);
}
