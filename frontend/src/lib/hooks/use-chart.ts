import { useQuery } from "@tanstack/react-query";

import { type Chart, chartQueries } from "@/lib/api/chart";
import { FIRST_DAY } from "@/lib/chart-data";

const keep = (previous: Chart | undefined) => previous;

/**
 * 전체 기간의 차트. 크고 느려서(1MB, 3~5초) 처음 열 때는 최근 봉을 먼저 준다.
 * 최근 봉이 보일 기간(from 부터)을 다 담지 못하면 전체를 기다린다. 전체를 받은 뒤에는 짧은 차트로 돌아가지 않는다.
 */
export function useChart(
  code: string,
  query: Record<string, string>,
  from: string,
  recentFrom: string,
) {
  // 지표를 바꾸는 동안 이전 차트를 그대로 둔다
  const full = useQuery({ ...chartQueries.daily(code, FIRST_DAY, query), placeholderData: keep });
  const recent = useQuery({
    ...chartQueries.daily(code, recentFrom, query),
    placeholderData: keep,
    refetchInterval: false,
    enabled: from >= recentFrom && full.isPending,
  });
  // 최근에 거래가 없는 종목은 빈 차트가 온다. 시세가 없는 종목인지는 전체를 받아야 안다
  // 지표를 바꾼 뒤 전체를 받지 못했을 때, 앞의 지표로 받은 최근 봉으로 돌아가지 않는다
  const usable = full.isPending || !recent.isPlaceholderData;
  const first = !full.data && usable && recent.data?.candles.length ? recent : undefined;
  const { data, isPlaceholderData } = first ?? full;
  return {
    data,
    error: full.error,
    /** 보일 기간의 앞쪽 봉을 아직 받지 못했다. 최근 봉을 보이는 동안 더 긴 기간을 골랐다 */
    clipped: first !== undefined && from < recentFrom,
    isPlaceholderData,
    // 간격마다 새로 받는 것은 알리지 않는다
    loading: full.isFetching && (full.isPending || full.isPlaceholderData),
  };
}
