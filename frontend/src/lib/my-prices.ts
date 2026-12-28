import { pricePrecision } from "@/lib/price-lines";
import { createStoredValue } from "@/lib/stored-value";
import { SYMBOL_CODE } from "@/lib/watchlist";

/** 사용자가 직접 적은 가격(산 가격, 목표가 등). 계산한 금액선과 달리 근거가 없다 */
export type MyPrice = { price: number; memo: string };
/** 종목 코드(대문자) → 높은 가격부터 */
export type MyPrices = Readonly<Record<string, readonly MyPrice[]>>;

export const MY_PRICES_MAX = 10; // 종목마다
export const MEMO_MAX = 20;
const DIGITS = 6; // 서버가 주는 시세도 소수 여섯째 자리까지다
export const MIN_PRICE = 10 ** -DIGITS;
/** 적은 가격이 없을 때(같은 참조라 차트를 다시 만들지 않는다) */
export const NO_PRICES: readonly MyPrice[] = [];

/** 관심종목처럼 브라우저에 둔다(ADR 0018) */
export const myPrices = createStoredValue("chartline.my-prices", parseMyPrices);

/** 형식이 틀린 항목을 버린다. 같은 가격은 뒤의 것이 남는다 */
export function parseMyPrices(stored: unknown): MyPrices {
  return Object.fromEntries(
    Object.entries(Object(stored)).flatMap(([code, items]) => {
      const prices = Array.isArray(items) ? parsePrices(items) : [];
      return SYMBOL_CODE.test(code) && prices.length > 0 ? [[code, prices]] : [];
    }),
  );
}

function parsePrices(items: unknown[]): MyPrice[] {
  const prices = new Map<number, MyPrice>();
  for (const { price: raw, memo } of items.map(Object)) {
    const price = Number.isFinite(raw) ? Number(raw.toFixed(DIGITS)) : 0;
    if (price <= 0 || typeof memo !== "string") continue;
    prices.set(price, { price, memo: memo.trim().slice(0, MEMO_MAX) });
  }
  return [...prices.values()].slice(0, MY_PRICES_MAX).sort((a, b) => b.price - a.price);
}

export function addPrice(all: MyPrices, code: string, item: MyPrice): MyPrices {
  return parseMyPrices({ ...all, [code]: [...(all[code] ?? []), item] });
}

export function removePrice(all: MyPrices, code: string, price: number): MyPrices {
  return parseMyPrices({ ...all, [code]: (all[code] ?? []).filter((p) => p.price !== price) });
}

/** all 은 그대로 두고 added 에만 있는 가격을 더한다 */
export function mergePrices(all: MyPrices, added: MyPrices): MyPrices {
  const merged = Object.entries(added).map(([code, items]) => {
    const own = all[code] ?? [];
    return [code, [...own, ...items.filter(({ price }) => !own.some((p) => p.price === price))]];
  });
  return parseMyPrices({ ...all, ...Object.fromEntries(merged) });
}

export function myPriceTitle({ memo }: MyPrice): string {
  return memo || "내 가격";
}

/** 적은 대로 보인다. 시세의 자릿수로 줄이면 환율·금리·싼 코인에서 다른 가격이 같아 보인다 */
export function myPriceText({ price }: MyPrice, code: string): string {
  return price.toLocaleString("ko-KR", {
    minimumFractionDigits: pricePrecision(code),
    maximumFractionDigits: DIGITS,
  });
}

const GAP = new Intl.NumberFormat("ko-KR", {
  style: "percent",
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  signDisplay: "exceptZero",
});

/** 지금 가격에서 그 가격까지: "+4.2%". 지금 가격이 0 이하(2020년 WTI)면 비율에 뜻이 없다 */
export function gapText({ price }: MyPrice, current: number): string {
  return current > 0 ? GAP.format(price / current - 1) : "–";
}

/** 카드에 적을 가장 가까운 가격: "목표 80,000까지 +4.2%" */
export function nearestText(
  prices: readonly MyPrice[],
  current: number,
  code: string,
): string | undefined {
  const [nearest] = prices.toSorted(
    (a, b) => Math.abs(a.price - current) - Math.abs(b.price - current),
  );
  if (!nearest) return undefined;
  return `${myPriceTitle(nearest)} ${myPriceText(nearest, code)}까지 ${gapText(nearest, current)}`;
}

/** 저장한 그림에 적을 줄 */
export function myPriceNotes(prices: readonly MyPrice[], code: string): string[] {
  if (prices.length === 0) return [];
  const items = prices.map((p) => `${myPriceTitle(p)} ${myPriceText(p, code)}`);
  return [`내 가격선(직접 적은 값): ${items.join(", ")}`];
}
