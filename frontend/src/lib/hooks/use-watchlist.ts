import { type Watchlist, watchlist } from "@/lib/watchlist";

import { useStoredValue } from "./use-stored-value";

/** 관심종목. 서버에서 그린 화면(정적 HTML)에서는 목록을 아직 몰라 null 이다 */
export function useWatchlist(): { items: Watchlist | null; saved: boolean } {
  const { value: items, saved } = useStoredValue(watchlist);
  return { items, saved };
}
