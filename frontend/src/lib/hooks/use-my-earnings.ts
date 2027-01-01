import { useQuery } from "@tanstack/react-query";

import { earningsQueries } from "@/lib/api/earnings";
import { exDividends, upcomingEarnings } from "@/lib/earnings";
import { holdings } from "@/lib/holdings";
import { countryOf } from "@/lib/symbol-name";
import type { Watchlist } from "@/lib/watchlist";

import { useStoredValue } from "./use-stored-value";
import { useWatchlist } from "./use-watchlist";

function useEarningsOf(items: Watchlist) {
  const { data, isError, isLoading, isPlaceholderData } = useQuery({
    ...earningsQueries.schedule(items.map(({ code }) => code).toSorted()),
    enabled: items.length > 0,
    placeholderData: (previous) => previous, // 종목을 넣고 빼는 동안 나머지를 그대로 둔다
  });
  return {
    source: data?.source,
    earnings: data ? upcomingEarnings(items, data) : [],
    dividends: data ? exDividends(items, data) : [],
    loading: isLoading || (items.length > 0 && isPlaceholderData),
    failed: isError || (!isPlaceholderData && !!data?.items.some(({ failed }) => failed)),
    dividendFailed: !isPlaceholderData && !!data?.items.some((item) => item.ex_dividend_failed),
  };
}

/** 관심종목과 보유 종목의 다음 실적 발표일과 배당락일. 한 번에 40개까지라 둘을 따로 묻는다 */
export function useMyEarnings() {
  const { items } = useWatchlist();
  const { value: held } = useStoredValue(holdings);
  const listed = ({ code }: { code: string }) => countryOf(code) !== undefined;
  const watched = items?.filter(listed) ?? [];
  const codes = new Set(watched.map(({ code }) => code));
  const owned = held?.filter((item) => listed(item) && !codes.has(item.code)) ?? [];
  const parts = [useEarningsOf(watched), useEarningsOf(owned)];
  return {
    source: parts.find(({ source }) => source)?.source,
    earnings: parts.flatMap(({ earnings }) => earnings),
    dividends: parts.flatMap(({ dividends }) => dividends),
    loading: parts.some(({ loading }) => loading),
    failed: parts.some(({ failed }) => failed),
    dividendFailed: parts.some(({ dividendFailed }) => dividendFailed),
    empty: items !== null && held !== null && watched.length + owned.length === 0,
  };
}
