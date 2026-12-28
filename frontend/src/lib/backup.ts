import { type Holdings, parseHoldings } from "@/lib/holdings";
import { mergePrices, type MyPrices, parseMyPrices } from "@/lib/my-prices";
import { addTo, parseWatchlist, type Watchlist } from "@/lib/watchlist";

/** 다시 만들 수 없는 것만 담는다. 화면 설정과 최근 본 종목은 넣지 않는다 */
export type Backup = { watchlist: Watchlist; prices: MyPrices; holdings: Holdings };

const FORMAT = { app: "chartline", version: 1 };

export function backupText({ watchlist, prices, holdings }: Backup): string {
  return JSON.stringify({ ...FORMAT, watchlist, my_prices: prices, holdings }, null, 2);
}

/** 우리 백업 파일이 아니면 null. 형식이 틀린 항목은 저장값을 읽을 때처럼 버린다 */
export function parseBackup(text: string): Backup | null {
  try {
    const { app, version, watchlist, my_prices, holdings } = Object(JSON.parse(text));
    if (app !== FORMAT.app || version !== FORMAT.version) return null;
    return {
      watchlist: parseWatchlist(watchlist, Infinity),
      prices: parseMyPrices(my_prices),
      holdings: parseHoldings(holdings, Infinity), // 예전 파일에는 없다
    };
  } catch {
    return null;
  }
}

/** 지금 것을 그대로 두고 파일에만 있는 것을 뒤에 더한다. 자리가 없으면 넣지 않는다 */
export function merge(current: Backup, added: Backup): Backup {
  return {
    watchlist: added.watchlist.reduce(addTo, current.watchlist),
    prices: mergePrices(current.prices, added.prices),
    holdings: parseHoldings([...current.holdings, ...added.holdings]), // 같은 종목은 앞의 것이 남는다
  };
}

const priceCount = (prices: MyPrices) => Object.values(prices).flat().length;

const missing = (from: readonly { code: string }[], list: readonly { code: string }[]) => {
  const has = new Set(list.map(({ code }) => code));
  return from.filter(({ code }) => !has.has(code)).length;
};

/** "관심종목 2개, 내 가격 1개, 보유 종목 0개를 더했습니다." 넣지 못한 것이 있으면 함께 알린다 */
export function mergeText(before: Backup, added: Backup): string {
  const after = merge(before, added);
  const items = after.watchlist.length - before.watchlist.length;
  const prices = priceCount(after.prices) - priceCount(before.prices);
  const own = after.holdings.length - before.holdings.length;
  const left =
    missing(added.watchlist, after.watchlist) +
    missing(added.holdings, after.holdings) +
    Object.entries(added.prices)
      .flatMap(([code, own]) => own.map(({ price }) => ({ code, price })))
      .filter(({ code, price }) => !after.prices[code]?.some((p) => p.price === price)).length;
  const done =
    items + prices + own > 0
      ? `관심종목 ${items}개, 내 가격 ${prices}개, 보유 종목 ${own}개를 더했습니다.`
      : "새로 더할 것이 없습니다.";
  return left > 0 ? `${done} 자리가 모자라 ${left}개는 넣지 못했습니다.` : done;
}
