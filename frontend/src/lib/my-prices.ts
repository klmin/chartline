import { pricePrecision } from "@/lib/price-lines";
import { createStoredValue } from "@/lib/stored-value";
import { SYMBOL_CODE } from "@/lib/watchlist";

/** 사용자가 직접 적은 가격(산 가격, 목표가 등). 계산한 금액선과 달리 근거가 없다 */
export type MyPrice = {
  price: number;
  memo: string;
  /** 적을 때의 종가. 어느 쪽에서 다가가는지 알아야 닿았는지 판단한다. 예전에 적은 것에는 없다 */
  from?: number;
  /** 닿았다고 알린 가격(ADR 0033). open 은 안내를 아직 닫지 않았다. 지웠다가 다시 적으면 새로 알린다 */
  alert?: "open" | "closed";
};
/** 종목 코드(대문자) → 높은 가격부터 */
export type MyPrices = Readonly<Record<string, readonly MyPrice[]>>;

export const MY_PRICES_MAX = 10; // 종목마다
export const MEMO_MAX = 20;
const DIGITS = 6; // 서버가 주는 시세도 소수 여섯째 자리까지다
export const MIN_PRICE = 10 ** -DIGITS;
/** 적은 가격이 없을 때(같은 참조라 차트를 다시 만들지 않는다) */
export const NO_PRICES: readonly MyPrice[] = [];

/** 관심종목처럼 브라우저에 둔다. 로그인하면 계정에도 저장한다(ADR 0038) */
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
  for (const { price: raw, memo, from, alert } of items.map(Object)) {
    const price = Number.isFinite(raw) ? Number(raw.toFixed(DIGITS)) : 0;
    if (price <= 0 || typeof memo !== "string") continue;
    prices.set(price, {
      price,
      memo: memo.trim().slice(0, MEMO_MAX),
      ...(Number.isFinite(from) && { from }),
      ...((alert === "open" || alert === "closed") && { alert }),
    });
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
    maximumFractionDigits: 12, // 보유에 적은 산 가격은 자릿수를 깎지 않는다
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

/** 시세는 float32 라 342.43 이 342.429993 으로 온다. 그 오차(약 6e-8)는 같은 가격으로 본다 */
const isSame = (a: number, b: number) => Math.abs(a - b) <= Math.abs(b) * 1e-6;

/** 적을 때의 종가에서 그 가격까지 왔거나 지나쳤는지. 지금 가격만 보므로 잠깐 닿았다 돌아온 것은 모른다 */
export function isReached({ price, from }: MyPrice, current: number): boolean {
  if (from === undefined || isSame(from, price)) return false;
  return isSame(current, price) || from < price === current > price;
}

/** 카드에 적을 가격 하나. 닿은 것이 먼저고, 그다음은 가까운 순이다: "목표 80,000 도달", "목표 80,000까지 +4.2%" */
export function cardNote(
  prices: readonly MyPrice[],
  current: number,
  code: string,
): { text: string; reached: boolean } | undefined {
  const distance = (p: MyPrice) => Math.abs(p.price - current);
  const byDistance = prices.toSorted((a, b) => distance(a) - distance(b));
  const hit = byDistance.find((p) => isReached(p, current));
  const shown = hit ?? byDistance[0];
  if (!shown) return undefined;
  const name = `${myPriceTitle(shown)} ${myPriceText(shown, code)}`;
  return hit
    ? { text: `${name} 도달`, reached: true }
    : { text: `${name}까지 ${gapText(shown, current)}`, reached: false };
}

/** 저장한 그림에 적을 줄 */
export function myPriceNotes(prices: readonly MyPrice[], code: string): string[] {
  if (prices.length === 0) return [];
  const items = prices.map((p) => `${myPriceTitle(p)} ${myPriceText(p, code)}`);
  return [`내 가격선(직접 적은 값): ${items.join(", ")}`];
}
