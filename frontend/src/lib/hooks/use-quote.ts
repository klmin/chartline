import { useQuery } from "@tanstack/react-query";

import { REFRESH_MS } from "@/lib/api/overview";
import { quoteQueries } from "@/lib/api/quotes";
import type { QuoteItem } from "@/lib/live-chart";

const STALE_MS = 3 * REFRESH_MS;

/**
 * 한 종목의 현재값과 받은 시각(ms). 곁들이는 값이라 받지 못해도 차트는 그대로 쓴다.
 * 한동안 계속 실패하면 멈춘 값으로 새 봉을 덮지 않게 비운다. 가려진 탭에서 돌아와 받는 동안은 앞의 값을 둔다.
 */
export function useQuote(code: string, enabled: boolean): { item?: QuoteItem; receivedAt: number } {
  const { data, dataUpdatedAt, isError, errorUpdatedAt } = useQuery({
    ...quoteQueries.symbols([code]),
    enabled,
  });
  const stopped = isError && errorUpdatedAt - dataUpdatedAt > STALE_MS;
  return { item: stopped ? undefined : data?.items[0], receivedAt: dataUpdatedAt };
}
