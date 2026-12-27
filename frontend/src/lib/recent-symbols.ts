import { createStoredValue } from "@/lib/stored-value";
import { parseWatchlist, type Watchlist, type WatchItem } from "@/lib/watchlist";

export const RECENT_MAX = 10;

/** 최근에 차트를 본 종목. 앞이 가장 최근이다 */
export const recentSymbols = createStoredValue("chartline.recent-symbols", (stored) =>
  parseWatchlist(stored, RECENT_MAX),
);

export function visit(list: Watchlist, item: WatchItem): Watchlist {
  return parseWatchlist([item, ...list], RECENT_MAX);
}
