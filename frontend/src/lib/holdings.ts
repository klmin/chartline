import { createStoredValue } from "@/lib/stored-value";
import { SYMBOL_CODE, WATCHLIST_MAX } from "@/lib/watchlist";

/** 가진 종목. price 는 한 주를 산 평균 가격이고 그 종목의 통화다 */
export type Holding = { code: string; name: string; quantity: number; price: number };
export type Holdings = readonly Holding[];

export const HOLDINGS_MAX = WATCHLIST_MAX; // 서버의 시세 API 도 40개까지다
export const MIN_AMOUNT = 1e-12; // 0 만 막는다. 0.00001달러인 코인도 있다

/** 관심종목처럼 브라우저에 둔다. 로그인하면 계정에도 저장한다(ADR 0038) */
export const holdings = createStoredValue("chartline.holdings", (stored) => parseHoldings(stored));

/** 적은 대로 둔다. 자릿수를 깎으면 싼 코인을 많이 가졌을 때 손익이 달라진다 */
const amount = (raw: unknown) => (typeof raw === "number" && Number.isFinite(raw) ? raw : 0);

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

/** 0.3 − 0.1 이 0.19999999999999998 로 남지 않게 한다 */
const tidy = (value: number) => Number(value.toPrecision(14));

/** 더 산 뒤. 산 평균 가격은 쓴 금액 ÷ 가진 수량이다 */
export function buyMore(own: Holding, quantity: number, price: number): Holding {
  const total = own.quantity + quantity;
  const cost = own.quantity * own.price + quantity * price;
  return { ...own, quantity: tidy(total), price: tidy(cost / total) };
}

/** 고친 뒤의 보유. 다 팔았으면 null, 고칠 수 없으면 undefined */
export type Traded = Holding | null | undefined;

/** 목록에 지금 든 값에서 고친다. 없거나 고칠 수 없으면 그대로 둔다 */
export function tradeHolding(
  list: Holdings,
  code: string,
  trade: (own: Holding) => Traded,
): Holdings {
  const own = list.find((item) => item.code === code);
  const next = own && trade(own);
  if (next === undefined) return list;
  return next ? setHolding(list, next) : removeHolding(list, code);
}

/** 일부를 판 뒤. 산 평균 가격은 그대로다. 가진 것보다 많으면 undefined */
export function sellSome(own: Holding, quantity: number): Traded {
  const left = own.quantity - quantity;
  if (Math.abs(left) <= own.quantity * 1e-12) return null; // 0.1 + 0.2 에서 0.3 을 빼도 0 이 아니다
  return left < 0 ? undefined : { ...own, quantity: tidy(left) };
}

export type Profit = { value: number; gain: number; ratio: number };

/** 지금 가격으로 본 금액과 손익. 수수료·세금·배당은 넣지 않는다 */
export function profit({ quantity, price }: Holding, current: number): Profit {
  const [cost, value] = [quantity * price, quantity * current];
  return { value, gain: value - cost, ratio: value / cost - 1 };
}

const CURRENCIES = [
  { unit: "원", digits: 0, code: /\.(KS|KQ)$|-KRW$/ },
  // 접미사가 없으면 미국이다(AAPL, BRK-B, AAM-WTA). 달러가 아닌 코인(BTC-EUR)과 지수·환율·선물은 뺀다
  { unit: "달러", digits: 2, code: /^(?!.*-(KRW|EUR|JPY|GBP)$)[^.=^]+$/ },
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

/** 한 주의 가격. 싸면 자릿수를 늘려 0 으로 보이지 않게 한다: "71,200원", "0.0000125달러" */
export function unitPriceText(code: string, price: number): string {
  const { unit = "", digits = 2 } = currencyOf(code) ?? {};
  if (price >= (digits === 0 ? 100 : 1)) return moneyText(code, price);
  return price.toLocaleString("ko-KR", { maximumSignificantDigits: 4 }) + unit;
}

/** 반올림하지 않은 한 주의 가격. 다시 적어 되돌릴 때 쓴다: "70,333.333333333원" */
export const exactPriceText = (code: string, price: number) =>
  price.toLocaleString("ko-KR", { maximumSignificantDigits: 15 }) + (currencyOf(code)?.unit ?? "");

/** change 는 전 거래일 종가 대비 등락폭이고 모르면 null 이다. 서버가 준 값을 그대로 쓴다 */
export type Quote = { price: number; change: number | null };
type Change = Pick<Profit, "gain" | "ratio">;

/** 전 거래일보다 늘거나 준 금액. 오늘 산 것도 어제부터 가진 것으로 센다 */
export function dayChange({ quantity }: Holding, { price, change }: Quote): Change | null {
  if (change === null || price <= change) return null;
  return { gain: quantity * change, ratio: change / (price - change) };
}

export type Total = Profit & { unit: string; code: string; day: Change | null };

const sum = (values: readonly number[]) => values.reduce((total, value) => total + value, 0);

/** 통화마다의 합계. 시세를 모르는 종목이 있으면 그 통화는 합하지 않는다(일부만 더하면 틀린 합계다) */
export function totals(list: Holdings, quotes: ReadonlyMap<string, Quote>): Total[] {
  return CURRENCIES.flatMap(({ unit, code: pattern }) => {
    const items = list.filter(({ code }) => pattern.test(code));
    const first = items[0];
    if (!first || items.some(({ code }) => !quotes.has(code))) return [];
    const profits = items.map((item) => profit(item, quotes.get(item.code)!.price));
    const days = items.map((item) => dayChange(item, quotes.get(item.code)!));
    const value = sum(profits.map((p) => p.value));
    const gain = sum(profits.map((p) => p.gain));
    const moved = sum(days.map((day) => day?.gain ?? 0));
    const day = days.includes(null) ? null : { gain: moved, ratio: moved / (value - moved) };
    return [{ unit, code: first.code, value, gain, ratio: gain / (value - gain), day }];
  });
}

export const WON_PER_DOLLAR = "KRW=X"; // 1달러의 원화 가격

export const hasDollar = (list: Holdings) =>
  list.some(({ code }) => currencyOf(code)?.unit === "달러");

/** 원화로 바꾼 금액. 원과 달러가 아니면 null */
export function toWon(code: string, value: number, wonPerDollar: number): number | null {
  const unit = currencyOf(code)?.unit;
  return unit === "원" ? value : unit === "달러" ? value * wonPerDollar : null;
}

/** 통화마다의 합계를 원화로 합친 평가금액(ADR 0034). 합계를 내지 못한 통화가 있으면 null */
export function wonTotal(
  list: Holdings,
  sums: readonly Total[],
  wonPerDollar: number,
): number | null {
  const units = new Set(list.flatMap(({ code }) => currencyOf(code)?.unit ?? []));
  if (sums.length === 0 || sums.length < units.size) return null;
  return sum(sums.map(({ code, value }) => toWon(code, value, wonPerDollar) ?? 0));
}

/** 종목 → 최근 1년의 한 주 배당금. 배당이 없으면 0, 모르면 null 이거나 없다 */
export type TrailingDividends = ReadonlyMap<string, number | null>;

/** 최근 1년만큼 배당하면 한 해에 받을 금액(세전)과 지금 평가금액 대비 비율. 하나라도 모르면 null */
export function yearDividends(
  list: Holdings,
  trailing: TrailingDividends,
  value: number | undefined,
): { amount: number; ratio: number | null } | null {
  const amounts = list.map(({ code, quantity }) => {
    const paid = trailing.get(code) ?? null;
    return paid === null ? null : quantity * paid;
  });
  if (amounts.includes(null)) return null;
  const amount = sum(amounts.map(Number));
  return { amount, ratio: value ? amount / value : null };
}
