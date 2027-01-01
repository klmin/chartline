import { type Holdings, holdings } from "@/lib/holdings";
import {
  isReached,
  type MyPrice,
  myPrices,
  type MyPrices,
  myPriceText,
  myPriceTitle,
} from "@/lib/my-prices";
import { recentSymbols } from "@/lib/recent-symbols";
import { createStoredValue } from "@/lib/stored-value";
import { WATCHLIST_MAX, type Watchlist, watchlist } from "@/lib/watchlist";

/** 내 가격에 닿으면 알릴지. 모든 종목에 함께 쓴다(ADR 0033) */
export const alertsOn = createStoredValue(
  "chartline.price-alerts",
  (stored): boolean => stored === true,
);

export const ALERT_CODES_MAX = WATCHLIST_MAX; // 서버의 시세 API 도 40개까지다

export type Hit = { code: string; item: MyPrice };

/** 아직 알리지 않았고, 어느 쪽에서 다가가는지 아는 가격 */
const isWaiting = ({ from, alert }: MyPrice) => from !== undefined && alert === undefined;

/** 시세를 지켜볼 종목. 앞의 것이 먼저다: 관심종목, 그다음 나머지 */
export function waitingCodes(all: MyPrices, watched: Watchlist): string[] {
  const codes = Object.keys(all).filter((code) => all[code]!.some(isWaiting));
  const first = new Set(watched.map(({ code }) => code));
  return codes.toSorted((a, b) => Number(first.has(b)) - Number(first.has(a)));
}

/** 새로 닿은 가격 */
export function newHits(all: MyPrices, current: ReadonlyMap<string, number>): Hit[] {
  return Object.entries(all).flatMap(([code, items]) => {
    const price = current.get(code);
    if (price === undefined) return [];
    return items
      .filter((item) => isWaiting(item) && isReached(item, price))
      .map((item) => ({ code, item }));
  });
}

/** 알렸지만 아직 닫지 않은 가격 */
export function openHits(all: MyPrices): Hit[] {
  return Object.entries(all).flatMap(([code, items]) =>
    items.filter(({ alert }) => alert === "open").map((item) => ({ code, item })),
  );
}

export function markHits(all: MyPrices, hits: readonly Hit[], alert: MyPrice["alert"]): MyPrices {
  const has = (code: string, { price }: MyPrice) =>
    hits.some((hit) => hit.code === code && hit.item.price === price);
  return Object.fromEntries(
    Object.entries(all).map(([code, items]) => [
      code,
      items.map((item) => (has(code, item) ? { ...item, alert } : item)),
    ]),
  );
}

/** 새로 닿은 가격을 알린 것으로 적고 돌려준다. 탭이 여러 개여도 한 탭만 가져간다 */
export async function takeHits(current: ReadonlyMap<string, number>): Promise<Hit[]> {
  const take = () => {
    const hits = newHits(myPrices.current().value, current);
    if (hits.length > 0) myPrices.update((all) => markHits(all, hits, "open"));
    return hits;
  };
  // 저장소는 읽고 쓰는 사이에 다른 탭이 끼어들 수 있다
  return navigator.locks ? navigator.locks.request("chartline.price-alerts", take) : take();
}

/** 내 가격에는 이름이 없다. 다른 목록에 있으면 쓰고 없으면 코드다 */
export function nameOf(code: string): string {
  const lists: (Watchlist | Holdings)[] = [
    watchlist.current().value,
    holdings.current().value,
    recentSymbols.current().value,
  ];
  return lists.flat().find((item) => item.code === code)?.name ?? code;
}

/** "삼성전자 목표 80,000 도달" */
export const hitText = ({ code, item }: Hit) =>
  `${nameOf(code)} ${myPriceTitle(item)} ${myPriceText(item, code)} 도달`;

/** 서버의 알림과 같은 값(backend/app/push/prices.py). 같으면 브라우저가 하나로 합친다 */
function tagOf(hits: readonly Hit[]): string {
  const keys = hits.map(({ code, item }) => `${code} ${myPriceText(item, code)}`).toSorted();
  return `${keys[0]} ${keys.length}`;
}

/** 브라우저 알림을 띄운다. 한꺼번에 닿은 것은 하나로 모은다. 띄우지 못해도 화면의 안내가 남는다 */
export async function showNotification(
  hits: readonly Hit[],
  onOpen: (code: string) => void,
): Promise<void> {
  const [first] = hits;
  if (!first || typeof Notification === "undefined" || Notification.permission !== "granted")
    return;
  try {
    const title = hits.length === 1 ? hitText(first) : `내 가격 ${hits.length}개 도달`;
    const options = {
      body: hits.length === 1 ? "" : hits.map(hitText).join("\n"),
      icon: "/icon-192.png",
      tag: tagOf(hits),
      data: { code: first.code },
    };
    // 푸시를 켠 브라우저에서는 서비스 워커로 띄운다. 크롬은 같은 방법으로 띄운 것만 합친다
    const worker = await navigator.serviceWorker?.getRegistration();
    if (worker) return await worker.showNotification(title, options);
    const notification = new Notification(title, options);
    notification.onclick = () => {
      window.focus();
      onOpen(first.code);
      notification.close();
    };
  } catch {
    // 안드로이드의 크롬은 서비스 워커 없이 띄우지 못한다
  }
}
