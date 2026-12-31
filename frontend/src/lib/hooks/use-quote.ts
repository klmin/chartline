import { useQuery } from "@tanstack/react-query";

import { quoteQueries } from "@/lib/api/quotes";
import type { QuoteItem } from "@/lib/live-chart";

/** 한 종목의 현재값과 받은 시각(ms). 곁들이는 값이라 받지 못해도 차트는 그대로 쓴다 */
export function useQuote(code: string, enabled: boolean): { item?: QuoteItem; receivedAt: number } {
  const { data, dataUpdatedAt } = useQuery({ ...quoteQueries.symbols([code]), enabled });
  return { item: data?.items[0], receivedAt: dataUpdatedAt };
}
