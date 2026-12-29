import { createStoredValue } from "@/lib/stored-value";
import { countryOf, isCoin } from "@/lib/symbol-name";

/** 관심종목을 나눠 보는 묶음. 종목 코드로 정하므로 따로 저장하지 않는다. 앞에서부터 처음 맞는 묶음에 든다 */
const GROUPS = [
  { key: "kr", label: "국내", has: (code: string) => countryOf(code) === "KR" },
  { key: "us", label: "미국", has: (code: string) => countryOf(code) === "US" },
  { key: "coin", label: "코인", has: isCoin },
  { key: "etc", label: "그 밖", has: () => true }, // 지수·선물·환율·금리와 다른 나라 종목
] as const;
export type WatchGroup = "all" | (typeof GROUPS)[number]["key"];

/** 고른 묶음. all 은 나누지 않고 모두 보인다 */
export const watchGroup = createStoredValue<WatchGroup>(
  "chartline.watch-group",
  (stored) => GROUPS.find(({ key }) => key === stored)?.key ?? "all",
);

export const groupOf = (code: string) => GROUPS.find(({ has }) => has(code))!.key;

/** 고를 수 있는 묶음. 종목이 한 묶음뿐이면 나눌 것이 없어 비어 있다 */
export function groupsIn(
  items: readonly { code: string }[],
): readonly { key: WatchGroup; label: string }[] {
  const used = new Set(items.map(({ code }) => groupOf(code)));
  if (used.size < 2) return [];
  return [{ key: "all", label: "전체" }, ...GROUPS.filter(({ key }) => used.has(key))];
}
