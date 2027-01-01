import type { WatchStanding } from "@/lib/api/quotes";
import { createStoredValue } from "@/lib/stored-value";
import { groupOf } from "@/lib/watch-group";

/** 관심종목을 카드로 볼지 상태 표로 볼지 */
export type WatchView = "cards" | "table";
export const watchView = createStoredValue<WatchView>("chartline.watch-view", (stored) =>
  stored === "table" ? "table" : "cards",
);

type Standing = NonNullable<WatchStanding["standing"]>;
export const COLUMNS = [
  { key: "rsi", name: "RSI" },
  { key: "from_ma20", name: "20일선" },
  { key: "from_ma60", name: "60일선" },
  { key: "from_high", name: "52주 고점" },
] as const satisfies readonly { key: keyof Standing; name: string }[];
export type Sort = { key: (typeof COLUMNS)[number]["key"]; direction: "ascending" | "descending" };

/** 누를 때마다 낮은 것부터, 높은 것부터, 내 순서 */
export function nextSort(sort: Sort | undefined, key: Sort["key"]): Sort | undefined {
  if (sort?.key !== key) return { key, direction: "ascending" };
  return sort.direction === "ascending" ? { key, direction: "descending" } : undefined;
}

/** 모르는 종목은 어느 쪽이든 뒤에 두고, 같으면 내 순서다 */
export function sortByStanding<T extends { code: string }>(
  items: readonly T[],
  sort: Sort | undefined,
  found: ReadonlyMap<string, Pick<WatchStanding, "standing">>,
): readonly T[] {
  if (!sort) return items;
  const sign = sort.direction === "ascending" ? 1 : -1;
  const rank = ({ code }: T) => {
    const value = found.get(code)?.standing?.[sort.key];
    return value == null ? Number.MAX_VALUE : sign * value;
  };
  return items.toSorted((a, b) => rank(a) - rank(b));
}

/** 같은 묶음의 가장 최근 날짜보다 뒤처진 종목 → 그 날짜. 시장마다 쉬는 날이 달라 묶음 안에서만 견주고,
 * 여러 시장이 섞인 "그 밖"은 견주지 않는다 */
export function lateDays(found: Iterable<WatchStanding>): ReadonlyMap<string, string> {
  const days = [...found].flatMap(({ code, standing }) =>
    standing && groupOf(code) !== "etc"
      ? [{ code, group: groupOf(code), day: standing.as_of }]
      : [],
  );
  const latest = new Map<string, string>();
  for (const { group, day } of days) if (day > (latest.get(group) ?? "")) latest.set(group, day);
  return new Map(
    days.flatMap(({ code, group, day }) => (day < latest.get(group)! ? [[code, day]] : [])),
  );
}
