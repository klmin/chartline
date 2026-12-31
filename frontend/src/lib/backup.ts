import { type Holdings, parseHoldings } from "@/lib/holdings";
import { mergePrices, type MyPrices, parseMyPrices } from "@/lib/my-prices";
import { mergeNotes, type Notes, parseNotes } from "@/lib/notes";
import { parseSales, type Sales } from "@/lib/sales";
import { addTo, parseWatchlist, type Watchlist } from "@/lib/watchlist";

/** 다시 만들 수 없는 것만 담는다. 화면 설정과 최근 본 종목은 넣지 않는다 */
export type Backup = {
  watchlist: Watchlist;
  prices: MyPrices;
  holdings: Holdings;
  notes: Notes;
  sales: Sales;
};

const FORMAT = { app: "chartline", version: 1 };

export function backupText({ watchlist, prices, holdings, notes, sales }: Backup): string {
  return JSON.stringify(
    { ...FORMAT, watchlist, my_prices: prices, holdings, notes, sales },
    null,
    2,
  );
}

/** 우리 백업 파일이 아니면 null. 형식이 틀린 항목은 저장값을 읽을 때처럼 버린다 */
export function parseBackup(text: string): Backup | null {
  try {
    const { app, version, watchlist, my_prices, holdings, notes, sales } = Object(JSON.parse(text));
    if (app !== FORMAT.app || version !== FORMAT.version) return null;
    return {
      watchlist: parseWatchlist(watchlist, Infinity),
      prices: parseMyPrices(my_prices),
      // 예전 파일에는 없다
      holdings: parseHoldings(holdings, Infinity),
      notes: parseNotes(notes, Infinity),
      sales: parseSales(sales, Infinity),
    };
  } catch {
    return null;
  }
}

/** 지금 것을 그대로 두고 added 에만 있는 것을 뒤에 더한다. 자리가 없으면 넣지 않는다 */
export const mergers = {
  watchlist: (now: Watchlist, added: Watchlist) => added.reduce(addTo, now),
  prices: mergePrices,
  // 같은 종목은 앞의 것이 남는다
  holdings: (now: Holdings, added: Holdings) => parseHoldings([...now, ...added]),
  notes: mergeNotes,
  sales: (now: Sales, added: Sales) => parseSales([...now, ...added]),
};

export function merge(current: Backup, added: Backup): Backup {
  return {
    watchlist: mergers.watchlist(current.watchlist, added.watchlist),
    prices: mergers.prices(current.prices, added.prices),
    holdings: mergers.holdings(current.holdings, added.holdings),
    notes: mergers.notes(current.notes, added.notes),
    sales: mergers.sales(current.sales, added.sales),
  };
}

const priceCount = (prices: MyPrices) => Object.values(prices).flat().length;

const missing = (from: readonly { code: string }[], list: readonly { code: string }[]) => {
  const has = new Set(list.map(({ code }) => code));
  return from.filter(({ code }) => !has.has(code)).length;
};

/** "관심종목 2개, 내 가격 1개, 보유 종목 0개, 메모 0개, 판 기록 0개를 더했습니다." 넣지 못한 것이 있으면 함께 알린다 */
export function mergeText(before: Backup, added: Backup): string {
  const after = merge(before, added);
  const items = after.watchlist.length - before.watchlist.length;
  const prices = priceCount(after.prices) - priceCount(before.prices);
  const own = after.holdings.length - before.holdings.length;
  const count = Object.keys(after.notes).length - Object.keys(before.notes).length;
  const sold = after.sales.length - before.sales.length;
  const known = new Set(after.sales.map(({ id }) => id));
  const left =
    added.sales.filter(({ id }) => !known.has(id)).length +
    missing(added.watchlist, after.watchlist) +
    missing(added.holdings, after.holdings) +
    Object.keys(added.notes).filter((code) => !Object.hasOwn(after.notes, code)).length +
    Object.entries(added.prices)
      .flatMap(([code, own]) => own.map(({ price }) => ({ code, price })))
      .filter(({ code, price }) => !after.prices[code]?.some((p) => p.price === price)).length;
  const done =
    items + prices + own + count + sold > 0
      ? `관심종목 ${items}개, 내 가격 ${prices}개, 보유 종목 ${own}개, 메모 ${count}개, 판 기록 ${sold}개를 더했습니다.`
      : "새로 더할 것이 없습니다.";
  return left > 0 ? `${done} 자리가 모자라 ${left}개는 넣지 못했습니다.` : done;
}
