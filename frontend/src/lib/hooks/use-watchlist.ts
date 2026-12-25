import { useSyncExternalStore } from "react";

import { type Watchlist, watchlist } from "@/lib/watchlist";

const SERVER = { value: null, saved: true };

/** 관심종목. 서버에서 그린 화면(정적 HTML)에서는 목록을 아직 몰라 null 이다 */
export function useWatchlist(): { items: Watchlist | null; saved: boolean } {
  const { value: items, saved } = useSyncExternalStore<{
    value: Watchlist | null;
    saved: boolean;
  }>(watchlist.subscribe, watchlist.current, () => SERVER);
  return { items, saved };
}
