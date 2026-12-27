import type { Candle, Chart } from "@/lib/api/chart";
import { changeText } from "@/lib/market-overview";

/** 앞 봉 종가 대비 등락. 첫 봉이라 앞 봉이 없으면 null */
export function changeAt(candles: readonly Candle[], index: number) {
  const day = candles[index];
  const before = candles[index - 1];
  if (!day || !before?.c) return null;
  return changeText("price", {
    price: day.c,
    change: day.c - before.c,
    change_rate: day.c / before.c - 1,
    at: day.t,
  });
}

const COMPACT = new Intl.NumberFormat("ko-KR", { notation: "compact", maximumFractionDigits: 1 });

/** 그날의 평균 가격((고가+저가+종가)/3) × 거래량. 제공처가 거래대금을 주지 않아 어림한다 */
export function turnoverText({ h, l, c, v }: Candle, unit: string): string | null {
  return v == null ? null : `${COMPACT.format(((h + l + c) / 3) * v)}${unit}`;
}

const UNITS: Record<string, string> = { KS: "원", KQ: "원", "": "달러" };

/** 거래대금을 어림할 단위. 지수·선물·환율은 가격 × 거래량이 금액이 아니고, 다른 나라 종목은 통화를 몰라 null */
export function turnoverUnit({ code, kind }: Chart["symbol"]): string | null {
  if (kind !== "stock" && kind !== "etf") return null;
  return UNITS[/\.([A-Z]+)$/i.exec(code)?.[1]?.toUpperCase() ?? ""] ?? null;
}
