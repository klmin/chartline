import { createStoredValue } from "@/lib/stored-value";

/** name 은 추가할 때의 이름이다. 시세를 받지 못해도 목록을 보여 준다 */
export type WatchItem = { code: string; name: string };
export type Watchlist = readonly WatchItem[];

export const WATCHLIST_MAX = 40; // 서버의 시세 API 도 40개까지다(ADR 0018)
/** 대문자로 맞춘 종목 코드 */
export const SYMBOL_CODE = /^[A-Z0-9.\-=^]{1,20}$/; // 서버와 같은 형식. 어긋난 항목 하나로 시세 요청 전체가 거절된다

/** 브라우저에 저장하는 관심종목(ADR 0018). 로그인하면 계정에도 저장한다(ADR 0038) */
export const watchlist = createStoredValue("chartline.watchlist", (stored) =>
  parseWatchlist(stored),
);

/** 형식이 틀린 항목과 중복을 버리고 앞의 max 개만 */
export function parseWatchlist(stored: unknown, max = WATCHLIST_MAX): Watchlist {
  const items = new Map<string, WatchItem>();
  for (const { code, name } of Array.isArray(stored) ? stored.map(Object) : []) {
    if (typeof code !== "string" || typeof name !== "string") continue;
    const key = code.toUpperCase();
    if (SYMBOL_CODE.test(key) && !items.has(key)) items.set(key, { code: key, name });
  }
  return [...items.values()].slice(0, max);
}

export function addTo(list: Watchlist, item: WatchItem): Watchlist {
  return parseWatchlist([...list, item]);
}

export function removeFrom(list: Watchlist, code: string): Watchlist {
  return list.filter((item) => item.code !== code);
}

/** 한 자리 앞(-1)이나 뒤(1)로 옮긴다. 끝에서는 그대로다 */
export function moveIn(list: Watchlist, code: string, step: -1 | 1): Watchlist {
  const from = list.findIndex((item) => item.code === code);
  const [item, other] = [list[from], list[from + step]];
  return item && other ? list.with(from, other).with(from + step, item) : list;
}

/** 이름을 몰라 코드로 저장한 항목의 이름을 채운다 */
export function fillName(list: Watchlist, { code, name }: WatchItem): Watchlist {
  return list.map((item) => (item.code === code && item.name === code ? { code, name } : item));
}
