import { currencyOf, type Holding } from "@/lib/holdings";
import { createStoredValue } from "@/lib/stored-value";
import { SYMBOL_CODE } from "@/lib/watchlist";

/** 판 기록 하나. cost 는 팔 때의 산 평균 가격, price 는 판 가격이고 둘 다 한 주의 값이다 */
export type Sale = {
  id: string;
  code: string;
  name: string;
  /** 판 날(yyyy-mm-dd) */
  date: string;
  quantity: number;
  cost: number;
  price: number;
};
export type Sales = readonly Sale[];

export const SALES_MAX = 1000;

/** 보유처럼 브라우저에 둔다. 로그인하면 계정에도 저장한다(ADR 0038) */
export const sales = createStoredValue("chartline.sales", (stored) => parseSales(stored));

const isAmount = (raw: unknown) => typeof raw === "number" && Number.isFinite(raw) && raw > 0;

/** 달력에 있는 날인지. 2월 30일은 아니다 */
export function isDay(text: unknown): text is string {
  if (typeof text !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(text)) return false;
  const time = Date.parse(text);
  return !Number.isNaN(time) && new Date(time).toISOString().startsWith(text);
}

/** 형식이 틀린 항목과 중복을 버리고 앞의 max 개만 */
export function parseSales(stored: unknown, max = SALES_MAX): Sales {
  const items = new Map<string, Sale>();
  for (const item of Array.isArray(stored) ? stored.map(Object) : []) {
    const { id, code, name, date, quantity, cost, price } = item;
    if (![id, code, name].every((text) => typeof text === "string") || !id || items.has(id))
      continue;
    if (!SYMBOL_CODE.test(code) || !isDay(date) || ![quantity, cost, price].every(isAmount))
      continue;
    items.set(id, { id, code, name, date, quantity, cost, price });
  }
  return [...items.values()].slice(0, max);
}

/** 같은 날 같은 값으로 두 번 팔 수도 있어 값이 아니라 id 로 구별한다 */
export const newSale = (own: Holding, quantity: number, price: number, date: string): Sale => ({
  id: `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`,
  code: own.code,
  name: own.name,
  date,
  quantity,
  cost: own.price,
  price,
});

/** 뒤에 더한다. 이미 있거나 가득 찼으면 그대로다 */
export const addSale = (list: Sales, sale: Sale): Sales => parseSales([...list, sale]);

export const removeSale = (list: Sales, id: string): Sales => list.filter((s) => s.id !== id);

export type Realized = { gain: number; ratio: number };

/** 판 손익. 수수료·세금·배당은 넣지 않는다 */
export const realized = ({ quantity, cost, price }: Sale): Realized => ({
  gain: quantity * (price - cost),
  ratio: price / cost - 1,
});

/** 기록이 있는 해. 최근 것부터 */
export const saleYears = (list: Sales): string[] =>
  [...new Set(list.map(({ date }) => date.slice(0, 4)))].toSorted().toReversed();

/** 그 해에 판 것. 최근 것부터, 같은 날이면 나중에 적은 것부터 */
export const salesIn = (list: Sales, year: string): Sales =>
  list
    .filter(({ date }) => date.startsWith(year))
    .toReversed()
    .toSorted((a, b) => b.date.localeCompare(a.date));

/** 통화마다의 합계. 비율은 판 것을 산 금액 대비다. 통화를 모르는 종목은 넣지 않는다 */
export function saleTotals(list: Sales): (Realized & { unit: string; code: string })[] {
  const sums = new Map<string, { code: string; gain: number; cost: number }>();
  for (const sale of list) {
    const unit = currencyOf(sale.code)?.unit;
    if (!unit) continue;
    const { code, gain, cost } = sums.get(unit) ?? { code: sale.code, gain: 0, cost: 0 };
    sums.set(unit, {
      code,
      gain: gain + realized(sale).gain,
      cost: cost + sale.quantity * sale.cost,
    });
  }
  return [...sums].map(([unit, { code, gain, cost }]) => ({
    unit,
    code,
    gain,
    ratio: gain / cost,
  }));
}
