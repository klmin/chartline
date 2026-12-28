import { createStoredValue } from "@/lib/stored-value";
import { SYMBOL_CODE, WATCHLIST_MAX } from "@/lib/watchlist";

/** 가진 종목. price 는 한 주를 산 평균 가격이고 그 종목의 통화다 */
export type Holding = { code: string; name: string; quantity: number; price: number };
export type Holdings = readonly Holding[];

export const HOLDINGS_MAX = WATCHLIST_MAX; // 서버의 시세 API 도 40개까지다
const DIGITS = 6; // 코인은 소수로 산다
export const MIN_AMOUNT = 10 ** -DIGITS;

/** 관심종목처럼 브라우저에 두고 서버로 보내지 않는다(ADR 0018) */
export const holdings = createStoredValue("chartline.holdings", (stored) => parseHoldings(stored));

const amount = (raw: unknown) =>
  typeof raw === "number" && Number.isFinite(raw) ? Number(raw.toFixed(DIGITS)) : 0;

/** 형식이 틀린 항목과 중복을 버리고 앞의 max 개만 */
export function parseHoldings(stored: unknown, max = HOLDINGS_MAX): Holdings {
  const items = new Map<string, Holding>();
  for (const item of Array.isArray(stored) ? stored.map(Object) : []) {
    if (typeof item.code !== "string" || typeof item.name !== "string") continue;
    const code = item.code.toUpperCase();
    const [quantity, price] = [amount(item.quantity), amount(item.price)];
    if (!SYMBOL_CODE.test(code) || items.has(code) || quantity <= 0 || price <= 0) continue;
    items.set(code, { code, name: item.name, quantity, price });
  }
  return [...items.values()].slice(0, max);
}

/** 있으면 그 자리에서 바꾸고 없으면 뒤에 더한다 */
export function setHolding(list: Holdings, item: Holding): Holdings {
  const has = list.some(({ code }) => code === item.code);
  return parseHoldings(has ? list.map((h) => (h.code === item.code ? item : h)) : [...list, item]);
}

export function removeHolding(list: Holdings, code: string): Holdings {
  return list.filter((item) => item.code !== code);
}

export type Profit = { value: number; gain: number; ratio: number };

/** 지금 가격으로 본 금액과 손익. 수수료·세금·배당은 넣지 않는다 */
export function profit({ quantity, price }: Holding, current: number): Profit {
  const [cost, value] = [quantity * price, quantity * current];
  return { value, gain: value - cost, ratio: value / cost - 1 };
}

const CURRENCIES = [
  { unit: "원", digits: 0, code: /\.(KS|KQ)$|-KRW$/ },
  { unit: "달러", digits: 2, code: /-USD$|^[A-Z]+(-[A-Z]{1,2})?$/ }, // AAPL, BRK-B, BTC-USD
] as const;

/** 코드로 통화를 안다. 다른 나라 종목은 몰라 합계에 넣지 않는다 */
export const currencyOf = (code: string) => CURRENCIES.find((c) => c.code.test(code));

/** "1,234원", "+1,234.50달러" */
export function moneyText(code: string, value: number, signed = false): string {
  const { unit = "", digits = 2 } = currencyOf(code) ?? {};
  const text = value.toLocaleString("ko-KR", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    signDisplay: signed ? "exceptZero" : "negative",
  });
  return text + unit;
}

/** 통화마다의 합계. 시세를 모르는 종목이 있으면 그 통화는 합하지 않는다(일부만 더하면 틀린 합계다) */
export function totals(list: Holdings, prices: ReadonlyMap<string, number>) {
  return CURRENCIES.flatMap(({ unit, code: pattern }) => {
    const items = list.filter(({ code }) => pattern.test(code));
    const first = items[0];
    if (!first || items.some(({ code }) => !prices.has(code))) return [];
    const profits = items.map((item) => profit(item, prices.get(item.code)!));
    const value = profits.reduce((sum, p) => sum + p.value, 0);
    const gain = profits.reduce((sum, p) => sum + p.gain, 0);
    return [{ unit, code: first.code, value, gain, ratio: gain / (value - gain) }];
  });
}
