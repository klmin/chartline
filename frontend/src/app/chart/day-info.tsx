import { useRef } from "react";

import type { Candle, Chart } from "@/lib/api/chart";
import { changeAt, turnoverText } from "@/lib/day-info";
import { unitPriceText } from "@/lib/holdings";
import { TREND_COLORS } from "@/lib/market-overview";
import { formatPrice } from "@/lib/price-lines";
import { cssColor } from "@/lib/theme";

/** 고른 날의 시가·고가·저가·종가, 앞 봉 대비 등락, 거래량, 어림한 거래대금 */
export function DayInfo({
  candles,
  index,
  precision,
  turnover,
  dividend,
  earnings,
  dateLabel,
  onUnpin,
}: {
  candles: readonly Candle[];
  index: number;
  precision: number;
  /** null 이면 거래대금 칸을 두지 않는다 */
  turnover: Chart["turnover"];
  /** 배당락일을 표시할 때만 준다. amount 가 없으면 그날은 배당이 없다 */
  dividend?: { code: string; amount?: number };
  /** 그 봉에 든 실적 발표일. 있을 때만 준다 */
  earnings?: string;
  dateLabel: string;
  /** 눌러서 고정한 날일 때만 준다 */
  onUnpin?: () => void;
}) {
  const group = useRef<HTMLDivElement>(null);
  const day = candles[index];
  if (!day) return null;
  const change = changeAt(candles, index);
  const color = change ? TREND_COLORS[change.trend] : undefined;
  const [up, down] = [TREND_COLORS.up, TREND_COLORS.down].map((c) => c && cssColor(c));
  const items: [name: string, value: string, color?: string][] = [
    ["시가", formatPrice(day.o, precision)],
    ["고가", formatPrice(day.h, precision), up],
    ["저가", formatPrice(day.l, precision), down],
    ["종가", formatPrice(day.c, precision)],
    ["등락", change?.text ?? "–", color && cssColor(color)],
    ["거래량", day.v == null ? "–" : formatPrice(day.v, 0)],
  ];
  if (turnover) items.push(["거래대금(어림)", turnoverText(turnover, index) ?? "–"]);
  if (dividend) {
    const { code, amount } = dividend;
    items.push(["배당금", amount === undefined ? "–" : unitPriceText(code, amount)]);
  }
  if (earnings) items.push(["실적 발표", earnings]);
  return (
    <div ref={group} className="day-info" role="group" aria-label="고른 날의 시세" tabIndex={-1}>
      <dl>
        <div>
          <dt>{dateLabel}</dt>
          <dd>{day.t}</dd>
        </div>
        {items.map(([name, value, color]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd style={{ color }}>{value}</dd>
          </div>
        ))}
      </dl>
      {onUnpin && (
        <button
          type="button"
          onClick={() => {
            onUnpin();
            group.current?.focus(); // 단추가 사라져도 키보드 초점을 잃지 않는다
          }}
        >
          고정 풀기
        </button>
      )}
    </div>
  );
}
