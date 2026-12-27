import { useQuery } from "@tanstack/react-query";

import { quoteQueries } from "@/lib/api/quotes";

/** 카드의 추세선에 쓸 종가. 곁들이는 그림이라 받지 못해도 알리지 않는다. 종목을 넣고 빼는 동안 있던 것을 둔다 */
export function useTrends(codes: readonly string[]): ReadonlyMap<string, number[]> | undefined {
  return useQuery({
    ...quoteQueries.trends(codes),
    enabled: codes.length > 0,
    placeholderData: (previous) => previous,
  }).data;
}
