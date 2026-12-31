import type { Chart } from "@/lib/api/chart";
import { TREND_COLORS } from "@/lib/market-overview";
import { formatPercent, formatPrice } from "@/lib/price-lines";
import { cssColor } from "@/lib/theme";

/** 52주 최고·최저와, 마지막 종가가 거기서 얼마나 떨어져 있는지 */
export function YearRange({
  range: { high, high_date, from_high, low, low_date, from_low },
  close,
  precision,
}: {
  range: NonNullable<Chart["year_range"]>;
  /** 막대에 찍을 마지막 종가 */
  close: number | undefined;
  precision: number;
}) {
  const ends = [
    ["52주 최고", high, high_date, from_high, TREND_COLORS.up],
    ["52주 최저", low, low_date, from_low, TREND_COLORS.down],
  ] as const;
  return (
    <p className="year-range">
      {close !== undefined && high > low && (
        <span className="track" aria-hidden="true">
          <i style={{ left: `${((close - low) / (high - low)) * 100}%` }} />
        </span>
      )}
      {ends.map(([name, price, day, distance, color]) => (
        <span key={name}>
          {name} <b style={{ color: color && cssColor(color) }}>{formatPrice(price, precision)}</b>{" "}
          <small>
            {day}
            {distance != null && ` · 종가는 ${distanceText(distance)}`}
          </small>
        </span>
      ))}
      <small className="muted">일봉의 고가·저가(수정주가) 기준</small>
    </p>
  );
}

const distanceText = (ratio: number) =>
  ratio === 0 ? "같음" : `${formatPercent(Math.abs(ratio))} ${ratio > 0 ? "위" : "아래"}`;
