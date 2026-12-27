import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { quoteQueries } from "@/lib/api/quotes";

/** 카드의 추세선에 쓸 종가. 곁들이는 그림이라 받지 못해도 알리지 않는다 */
export function useTrends(codes: readonly string[]): ReadonlyMap<string, number[]> | undefined {
  const { data } = useQuery({ ...quoteQueries.trends(codes), enabled: codes.length > 0 });
  // 종목을 넣고 빼면 새 요청이라 data 가 빈다. 받을 때까지, 실패해도 나머지 선을 그대로 둔다
  const [last, setLast] = useState(data);
  if (data && data !== last) setLast(data);
  return data ?? last;
}
