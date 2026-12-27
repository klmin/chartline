import { createStoredValue } from "@/lib/stored-value";
import { parseWatchlist, type Watchlist, type WatchItem } from "@/lib/watchlist";

export const RECENT_MAX = 10;

/** 최근에 차트를 본 종목. 앞이 가장 최근이다 */
export const recentSymbols = createStoredValue("chartline.recent-symbols", (stored) =>
  parseWatchlist(stored, RECENT_MAX),
);

/** 종목 정보를 찾지 못하면 서버가 이름 자리에 코드를 준다. 그때는 알던 이름을 둔다 */
export function visit(list: Watchlist, { code, name }: WatchItem): Watchlist {
  const known = name === code ? list.find((item) => item.code === code)?.name : undefined;
  return parseWatchlist([{ code, name: known ?? name }, ...list], RECENT_MAX);
}
