import { useEffect, useSyncExternalStore } from "react";

import { recentSymbols, visit } from "@/lib/recent-symbols";
import type { Stored } from "@/lib/stored-value";
import type { Watchlist, WatchItem } from "@/lib/watchlist";

const SERVER: Stored<Watchlist> = { value: [], saved: true };

export function useRecentSymbols(): Watchlist {
  return useSyncExternalStore(recentSymbols.subscribe, recentSymbols.current, () => SERVER).value;
}

/** 차트를 받은 종목을 최근 본 종목의 맨 앞에 둔다. 없는 종목은 받지 못하므로 남지 않는다 */
export function useVisit(symbol: WatchItem | undefined): void {
  const { code, name } = symbol ?? {};
  useEffect(() => {
    if (code && name) recentSymbols.update((list) => visit(list, { code, name }));
  }, [code, name]);
}
