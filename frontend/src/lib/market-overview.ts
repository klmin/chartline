import type { MarketOverview } from "@/lib/api/overview";
import { formatPrice } from "@/lib/price-lines";
import type { ThemeColor } from "@/lib/theme";

export type OverviewItem = MarketOverview["groups"][number]["items"][number];
export type OverviewQuote = NonNullable<OverviewItem["quote"]>;
type Change = Pick<OverviewQuote, "change" | "change_rate">;
export type Trend = "up" | "down" | "flat";

/** 국내 관례: 상승 빨강, 하락 파랑 */
export const TREND_COLORS: Record<Trend, ThemeColor | undefined> = {
  up: { light: "#e03131", dark: "#fa5252" },
  down: { light: "#1c7ed6", dark: "#4dabf7" },
  flat: undefined,
};

const UNITS: Record<
  OverviewItem["unit"],
  {
    price: (value: number, precision: number) => string;
    change: (quote: Change) => number | null;
    suffix: string;
    digits: number;
  }
> = {
  price: {
    price: formatPrice,
    change: ({ change_rate }) => change_rate && change_rate * 100,
    suffix: "%",
    digits: 2,
  },
  // 값이 % 인 금리: 등락률 대신 등락폭을 bp(0.01%p)로
  percent: {
    price: (value) => `${formatPrice(value, 3)}%`,
    change: ({ change }) => change && change * 100,
    suffix: "bp",
    digits: 1,
  },
  // 두 금리의 차이
  spread: {
    price: (value) => `${formatPrice(value, 3)}%p`,
    change: ({ change }) => change && change * 100,
    suffix: "bp",
    digits: 1,
  },
};

/** precision 은 가격 항목의 소수 자릿수다. 금리는 늘 셋째 자리까지 */
export function priceText(unit: OverviewItem["unit"], quote: OverviewQuote, precision = 2): string {
  return UNITS[unit].price(quote.price, precision);
}

/** 국내와 미국 주식·ETF 의 장 구분. 실제로는 늦게 오는 시세라 "실시간"이라고 적지 않고 시각을 함께 적는다 */
export const SESSIONS: Record<NonNullable<OverviewQuote["session"]>, string> = {
  pre: "프리마켓",
  regular: "정규장",
  post: "애프터마켓",
  closed: "장 마감",
};

/** 현재값이 언제의 값인지. 시간외 가격을 따로 보이는 동안 현재값은 정규장 종가다 */
export const sessionText = ({ session, extended }: OverviewQuote) =>
  extended ? "정규장 종가" : session ? SESSIONS[session] : undefined;

const LATE_MS = 5 * 60_000; // 캐시와 갱신 간격(1분씩)보다 넉넉하다

/** 장이 열려 있는데 늦게 온 값이면 얼마나 늦었는지: "약 20분 지연" */
export function delayText({ session, at }: OverviewQuote, receivedAt: number): string | undefined {
  const late = receivedAt - Date.parse(at);
  return session === "regular" && late >= LATE_MS
    ? `약 ${Math.round(late / 60_000)}분 지연`
    : undefined;
}

/** 부호를 붙인 등락. 방향은 반올림한 값으로 정한다(0.00% 는 보합). 등락을 모르면 null */
export function changeText(
  unit: OverviewItem["unit"],
  quote: Change,
): { text: string; trend: Trend } | null {
  const { change, suffix, digits } = UNITS[unit];
  const value = change(quote);
  if (value === null) return null;
  // 1e-6: 2.975 가 2진 소수로 2.97499… 가 되어 내려가는 것을 막는다
  const size = (Math.round(Math.abs(value) * 10 ** digits + 1e-6) / 10 ** digits).toFixed(digits);
  const trend = Number(size) === 0 ? "flat" : value > 0 ? "up" : "down";
  const sign = { up: "+", down: "-", flat: "" }[trend];
  return { text: `${sign}${size}${suffix}`, trend };
}

/** 기준 시각을 보는 사람의 시간대로: "12. 23. 20:05". 하루 한 번 나오는 값은 날짜만 온다: "12. 24. 하루 한 번" */
export function timeText(at: string, timeZone?: string): string {
  if (!at.includes("T")) {
    const [, month, day] = at.split("-").map(Number);
    return `${month}. ${day}. 하루 한 번`;
  }
  return new Intl.DateTimeFormat("ko-KR", {
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone,
  }).format(new Date(at));
}
