import { useQuery } from "@tanstack/react-query";

import { type Earnings, earningsQueries } from "@/lib/api/earnings";

/** 실적 발표일. enabled 는 회사의 주식일 때만 켠다. 곁들이는 정보라 받지 못해도 차트는 그대로 쓴다 */
export function useEarnings(
  code: string,
  enabled: boolean,
): { earnings?: Earnings; failed: boolean } {
  const { data, isError } = useQuery({ ...earningsQueries.dates(code), enabled });
  return { earnings: enabled ? data : undefined, failed: enabled && isError };
}
