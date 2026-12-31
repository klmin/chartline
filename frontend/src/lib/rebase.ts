import { mergers } from "@/lib/backup";
import { type Holding, type Holdings, parseHoldings } from "@/lib/holdings";
import { type MyPrice, type MyPrices, parseMyPrices } from "@/lib/my-prices";
import { type Notes, NOTES_MAX, parseNotes } from "@/lib/notes";
import { parseSales, type Sale, type Sales } from "@/lib/sales";
import { parseWatchlist, type WatchItem, type Watchlist } from "@/lib/watchlist";

/** 저장한 값을 항목으로 나눠 견주는 방법. 두 기기에서 바꾼 것을 항목마다 합친다 */
export type Shape<T, E> = {
  parse: (stored: unknown) => T;
  entries: (value: T) => [key: string, item: E][];
  build: (items: ReadonlyMap<string, E>) => T;
  /** 앞의 것을 그대로 두고 뒤에만 있는 것을 더한다 */
  merge: (now: T, added: T) => T;
  /** 사람이 적은 내용. 저절로 바뀌는 것(알림 표시, 이름)은 두 기기에서 달라도 알리지 않는다 */
  content: (item: E) => unknown;
  name: (item: E, key: string) => string;
  /** 순서에도 뜻이 있는지. DB 는 객체의 키 순서를 지키지 않는다 */
  ordered: boolean;
};

export const watchlistShape: Shape<Watchlist, WatchItem> = {
  parse: (stored) => parseWatchlist(stored),
  entries: (list) => list.map((item) => [item.code, item]),
  build: (items) => parseWatchlist([...items.values()]),
  merge: mergers.watchlist,
  content: () => "",
  name: ({ name }) => name,
  ordered: true,
};

export const holdingsShape: Shape<Holdings, Holding> = {
  parse: (stored) => parseHoldings(stored),
  entries: (list) => list.map((item) => [item.code, item]),
  build: (items) => parseHoldings([...items.values()]),
  merge: mergers.holdings,
  content: ({ quantity, price }) => [quantity, price],
  name: ({ name }) => name,
  ordered: true,
};

export const salesShape: Shape<Sales, Sale> = {
  parse: (stored) => parseSales(stored),
  entries: (list) => list.map((item) => [item.id, item]),
  build: (items) => parseSales([...items.values()]),
  merge: mergers.sales,
  content: (sale) => sale,
  name: ({ date, name }) => `${date} ${name}`,
  ordered: true,
};

export const notesShape: Shape<Notes, string> = {
  parse: (stored) => parseNotes(stored),
  entries: Object.entries,
  // 숫자뿐인 코드는 객체에서 늘 앞에 오므로 넘치는 것을 먼저 자른다
  build: (items) => parseNotes(Object.fromEntries([...items].slice(0, NOTES_MAX))),
  merge: mergers.notes,
  content: (text) => text,
  name: (_, code) => code,
  ordered: false,
};

export const pricesShape: Shape<MyPrices, MyPrice & { code: string }> = {
  parse: parseMyPrices,
  entries: (all) =>
    Object.entries(all).flatMap(([code, items]) =>
      items.map((item): [string, MyPrice & { code: string }] => [
        `${code} ${item.price}`,
        { code, ...item },
      ]),
    ),
  build: (items) => {
    const all: Record<string, MyPrice[]> = {};
    for (const { code, ...item } of items.values()) (all[code] ??= []).push(item);
    return parseMyPrices(all);
  },
  merge: mergers.prices,
  content: ({ memo }) => memo,
  name: (_, key) => key,
  ordered: false,
};

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/** 내용이 같으면 같은 글이다 */
export function textOf<T, E>({ entries, ordered }: Shape<T, E>, value: T): string {
  const items = entries(value);
  return JSON.stringify(ordered ? items : items.toSorted(([a], [b]) => (a < b ? -1 : 1)));
}

/** base 에서 mine 으로 바꾼 것만 theirs 위에 얹는다. 같은 항목을 둘 다 바꿨으면 mine 이 남는다 */
export function rebase<T, E>(shape: Shape<T, E>, base: T, mine: T, theirs: T): T {
  const before = new Map(shape.entries(base));
  const after = new Map(shape.entries(mine));
  const next = new Map(shape.entries(theirs));
  for (const key of before.keys()) if (!after.has(key)) next.delete(key);
  for (const [key, item] of after) if (!same(before.get(key), item)) next.set(key, item);

  const moved = !same(
    [...before.keys()].filter((key) => after.has(key)),
    [...after.keys()].filter((key) => before.has(key)),
  );
  if (!shape.ordered || !moved) return shape.build(next);
  const placed = [...after.keys()].filter((key) => next.has(key));
  return shape.build(
    new Map([...new Set([...placed, ...next.keys()])].map((key) => [key, next.get(key)!])),
  );
}

/** 두 기기에서 서로 다르게 바꾼 항목과, 바꿨지만 자리가 없어 result 에 들지 못한 항목의 이름 */
export function clashes<T, E>(shape: Shape<T, E>, base: T, mine: T, theirs: T, result: T) {
  const [before, after, other, final] = [base, mine, theirs, result].map(
    (value) => new Map(shape.entries(value)),
  ) as [Map<string, E>, Map<string, E>, Map<string, E>, Map<string, E>];
  const content = (items: Map<string, E>, key: string) =>
    items.has(key) ? JSON.stringify(shape.content(items.get(key)!)) : undefined;
  const changed = [...new Set([...before.keys(), ...after.keys()])].filter(
    (key) => content(before, key) !== content(after, key),
  );
  const name = (key: string) => shape.name((after.get(key) ?? before.get(key))!, key);
  return {
    both: changed
      .filter((key) => {
        const now = content(other, key);
        return now !== content(before, key) && now !== content(after, key);
      })
      .map(name),
    dropped: changed.filter((key) => after.has(key) && !final.has(key)).map(name),
  };
}

/** added 의 항목 가운데 now 에 없거나 내용이 다른 것의 이름 */
export function unlike<T, E>(shape: Shape<T, E>, now: T, added: T): string[] {
  const items = new Map(shape.entries(now));
  return shape
    .entries(added)
    .filter(([key, item]) => {
      const own = items.get(key);
      return own === undefined || !same(shape.content(own), shape.content(item));
    })
    .map(([key, item]) => shape.name(item, key));
}
