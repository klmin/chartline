import type { SymbolQuotes } from "@/lib/api/quotes";
import { createStoredValue } from "@/lib/stored-value";

type Item = SymbolQuotes["items"][number];

/** 관심종목을 보이는 순서. mine 은 사용자가 정한 순서다 */
export const WATCH_ORDERS = [
  { key: "mine", label: "내 순서" },
  { key: "up", label: "많이 오른 순" },
  { key: "down", label: "많이 내린 순" },
] as const;
export type WatchOrder = (typeof WATCH_ORDERS)[number]["key"];

export const watchOrder = createStoredValue<WatchOrder>(
  "chartline.watch-order",
  (stored) => WATCH_ORDERS.find(({ key }) => key === stored)?.key ?? "mine",
);

/** 전 거래일 대비 등락률로 줄 세운다. 등락을 모르는 종목과 bp 로 보이는 금리는 어느 쪽이든 뒤에 두고, 같으면 내 순서다 */
export function sortByChange<T extends { code: string }>(
  items: readonly T[],
  order: WatchOrder,
  found: ReadonlyMap<string, Item>,
): readonly T[] {
  if (order === "mine") return items;
  const sign = order === "up" ? -1 : 1;
  const rank = ({ code }: T) => {
    const { unit, quote } = found.get(code) ?? {};
    const rate = quote?.change_rate;
    return unit !== "price" || rate == null ? Number.MAX_VALUE : sign * rate;
  };
  return items.toSorted((a, b) => rank(a) - rank(b));
}
