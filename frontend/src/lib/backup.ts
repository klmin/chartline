import { mergePrices, type MyPrices, parseMyPrices } from "@/lib/my-prices";
import { addTo, parseWatchlist, type Watchlist } from "@/lib/watchlist";

/** 다시 만들 수 없는 것만 담는다. 화면 설정과 최근 본 종목은 넣지 않는다 */
export type Backup = { watchlist: Watchlist; prices: MyPrices };

const FORMAT = { app: "chartline", version: 1 };

export function backupText({ watchlist, prices }: Backup): string {
  return JSON.stringify({ ...FORMAT, watchlist, my_prices: prices }, null, 2);
}

/** 우리 백업 파일이 아니면 null. 형식이 틀린 항목은 저장값을 읽을 때처럼 버린다 */
export function parseBackup(text: string): Backup | null {
  try {
    const { app, version, watchlist, my_prices } = Object(JSON.parse(text));
    if (app !== FORMAT.app || version !== FORMAT.version) return null;
    return { watchlist: parseWatchlist(watchlist, Infinity), prices: parseMyPrices(my_prices) };
  } catch {
    return null;
  }
}

/** 지금 것을 그대로 두고 파일에만 있는 것을 뒤에 더한다. 자리가 없으면 넣지 않는다 */
export function merge(current: Backup, added: Backup): Backup {
  return {
    watchlist: added.watchlist.reduce(addTo, current.watchlist),
    prices: mergePrices(current.prices, added.prices),
  };
}

const priceCount = (prices: MyPrices) => Object.values(prices).flat().length;

/** "관심종목 2개, 내 가격 1개를 더했습니다." 넣지 못한 것이 있으면 함께 알린다 */
export function mergeText(before: Backup, added: Backup): string {
  const after = merge(before, added);
  const items = after.watchlist.length - before.watchlist.length;
  const prices = priceCount(after.prices) - priceCount(before.prices);
  const has = new Set(after.watchlist.map(({ code }) => code));
  const left =
    added.watchlist.filter(({ code }) => !has.has(code)).length +
    Object.entries(added.prices)
      .flatMap(([code, own]) => own.map(({ price }) => ({ code, price })))
      .filter(({ code, price }) => !after.prices[code]?.some((p) => p.price === price)).length;
  const done =
    items + prices > 0
      ? `관심종목 ${items}개, 내 가격 ${prices}개를 더했습니다.`
      : "새로 더할 것이 없습니다.";
  return left > 0 ? `${done} 자리가 모자라 ${left}개는 넣지 못했습니다.` : done;
}
