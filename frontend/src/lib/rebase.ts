import { mergers } from "@/lib/backup";
import { exactPriceText, type Holding, type Holdings, parseHoldings } from "@/lib/holdings";
import { type MyPrice, type MyPrices, parseMyPrices } from "@/lib/my-prices";
import { type Notes, NOTES_MAX, parseNotes } from "@/lib/notes";
import { parseSales, type Sale, type Sales } from "@/lib/sales";
import { isCoin } from "@/lib/symbol-name";
import { parseWatchlist, type WatchItem, type Watchlist } from "@/lib/watchlist";

/** 저장한 값을 항목으로 나눠 견주는 방법. 두 기기에서 바꾼 것을 항목마다 합친다 */
export type Shape<T, E extends string | object> = {
  parse: (stored: unknown) => T;
  entries: (value: T) => [key: string, item: E][];
  build: (items: ReadonlyMap<string, E>) => T;
  /** 앞의 것을 그대로 두고 뒤에만 있는 것을 더한다 */
  merge: (now: T, added: T) => T;
  /** 저절로 바뀌는 필드(알림 표시, 이름). 이것만 바꾼 것은 고친 것으로 세지 않는다. 앞의 것에 딸린 것을 뒤에 둔다 */
  auto?: readonly (keyof E)[];
  name: (item: E, key: string) => string;
  /** 다른 기기의 값을 보고 고칠 수 있게 적는 글 */
  show?: (item: E) => string;
  /** 순서에도 뜻이 있는지. DB 는 객체의 키 순서를 지키지 않는다 */
  ordered: boolean;
};

export const watchlistShape: Shape<Watchlist, WatchItem> = {
  parse: (stored) => parseWatchlist(stored),
  entries: (list) => list.map((item) => [item.code, item]),
  build: (items) => parseWatchlist([...items.values()]),
  merge: mergers.watchlist,
  auto: ["name"],
  name: ({ name }) => name,
  ordered: true,
};

export const holdingsShape: Shape<Holdings, Holding> = {
  parse: (stored) => parseHoldings(stored),
  entries: (list) => list.map((item) => [item.code, item]),
  build: (items) => parseHoldings([...items.values()]),
  merge: mergers.holdings,
  auto: ["name"],
  name: ({ name }) => name,
  show: ({ code, quantity, price }) =>
    `${quantity.toLocaleString("ko-KR", { maximumFractionDigits: 12 })}${isCoin(code) ? "개" : "주"}, ${exactPriceText(code, price)}`,
  ordered: true,
};

export const salesShape: Shape<Sales, Sale> = {
  parse: (stored) => parseSales(stored),
  entries: (list) => list.map((item) => [item.id, item]),
  build: (items) => parseSales([...items.values()]),
  merge: mergers.sales,
  name: ({ date, name }) => `${date} ${name}`,
  ordered: true,
};

export const notesShape: Shape<Notes, string> = {
  parse: (stored) => parseNotes(stored),
  entries: Object.entries,
  // 숫자뿐인 코드는 객체에서 늘 앞에 오므로 넘치는 것을 먼저 자른다
  build: (items) => parseNotes(Object.fromEntries([...items].slice(0, NOTES_MAX))),
  merge: mergers.notes,
  name: (_, code) => code,
  show: (text) => `"${text}"`,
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
  auto: ["from", "alert"],
  name: (_, key) => key,
  show: ({ memo }) => `메모 "${memo}"`,
  ordered: false,
};

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/** 내용이 같으면 같은 글이다 */
export function textOf<T, E extends string | object>(
  { entries, ordered }: Shape<T, E>,
  value: T,
): string {
  const items = entries(value);
  return JSON.stringify(ordered ? items : items.toSorted(([a], [b]) => (a < b ? -1 : 1)));
}

/** 사람이 적은 내용만 */
const content = <E extends string | object>(auto: Shape<never, E>["auto"], item: E | undefined) =>
  JSON.stringify(item, (field, value) => (auto?.includes(field as keyof E) ? undefined : value));

/**
 * base 에서 mine 으로 바꾼 항목만 theirs 위에 얹는다. 둘 다 고친 항목은 mine 이 남는다.
 * pending 은 보냈지만 답을 받지 못한 값이다. theirs 에 그대로 있는 항목은 도착한 것이라 base 대신 쓴다.
 * both 는 그때 덮은 theirs 의 값, dropped 는 자리가 없어 들지 못한 항목이다
 */
export function rebase<T, E extends string | object>(
  shape: Shape<T, E>,
  base: T,
  mine: T,
  theirs: T,
  pending: T = base,
) {
  const { auto = [], entries, build, name, show = String } = shape;
  /** 저절로 바뀌는 필드만 when 이면 one 의 것으로, 아니면 other 의 것으로 바꾼다 */
  const withAuto = (item: E, when: (field: keyof E) => boolean, one?: E, other?: E): E => {
    if (auto.length === 0) return item; // 글은 필드가 없다
    const fields = auto.map((field) => [field, (when(field) ? one : other)?.[field]]);
    return Object.assign({}, item, Object.fromEntries(fields));
  };
  const [before, after, other] = [base, mine, theirs].map((value) => new Map(entries(value))) as [
    Map<string, E>,
    Map<string, E>,
    Map<string, E>,
  ];
  const sent = new Map(entries(pending));
  for (const key of new Set([...before.keys(), ...sent.keys()])) {
    const [old, item, now] = [before.get(key), sent.get(key), other.get(key)];
    if (content(auto, item) !== content(auto, now)) continue;
    const arrived = (field: keyof E) => same(item?.[field], now?.[field]);
    if (item === undefined) before.delete(key);
    else before.set(key, withAuto(item, arrived, item, old));
  }
  const next = new Map(other);
  const both: string[] = [];
  for (const key of new Set([...before.keys(), ...after.keys()])) {
    const [old, own, now] = [before.get(key), after.get(key), other.get(key)];
    const [was, wrote, has] = [old, own, now].map((item) => content(auto, item));
    if (wrote !== was && has !== was && has !== wrote)
      both.push(
        `${name((own ?? old)!, key)}: ${now === undefined ? "다른 기기에서는 지웠습니다" : `다른 기기의 값은 ${show(now)}`}`,
      );
    const kept = wrote === was ? now : own;
    if (own === undefined || kept === undefined) {
      if (kept === undefined) next.delete(key);
      continue;
    }
    // 저절로 바뀐 필드는 어느 쪽 내용이 남든 바꾼 쪽의 것을 쓴다.
    // 가격을 다시 적으면 from 이 바뀌고 옛 alert 는 뜻을 잃는다. 먼저 바뀐 필드의 주인 것을 모두 쓴다
    const first = auto.find(
      (field) => !same(old?.[field], own[field]) || !same(old?.[field], now?.[field]),
    );
    const owns = now === undefined || (first !== undefined && !same(old?.[first], own[first]));
    next.set(
      key,
      withAuto(kept, () => owns, own, now),
    );
  }

  // 자리는 서버에 있던 것이 먼저 갖는다. 순서는 그 뒤에 맞춘다
  let value = build(next);
  const placed = new Map(entries(value));
  const order = [...after.keys()];
  const unmoved = [...new Set([...before.keys(), ...order])].filter((key) => after.has(key));
  if (shape.ordered && !same(order, unmoved)) {
    const keys = new Set([...order, ...placed.keys()].filter((key) => placed.has(key)));
    value = build(new Map([...keys].map((key) => [key, placed.get(key)!])));
  }
  const dropped = [...next].flatMap(([key, item]) => (placed.has(key) ? [] : [name(item, key)]));
  return { value, both, dropped };
}

/** added 의 항목 가운데 now 에 없거나 내용이 다른 것의 이름 */
export function unlike<T, E extends string | object>(
  { entries, auto, name }: Shape<T, E>,
  now: T,
  added: T,
): string[] {
  const items = new Map(entries(now));
  return entries(added).flatMap(([key, item]) =>
    content(auto, items.get(key)) === content(auto, item) ? [] : [name(item, key)],
  );
}
