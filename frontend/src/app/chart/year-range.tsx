import type { Chart } from "@/lib/api/chart";
import { formatPercent, formatPrice } from "@/lib/price-lines";

/** 52주 최고·최저와, 마지막 종가가 거기서 얼마나 떨어져 있는지 */
export function YearRange({
  range: { high, high_date, from_high, low, low_date, from_low },
  precision,
}: {
  range: NonNullable<Chart["year_range"]>;
  precision: number;
}) {
  const ends = [
    ["52주 최고", high, high_date, from_high],
    ["52주 최저", low, low_date, from_low],
  ] as const;
  return (
    <p
      className="year-range"
      title="장중 고가·저가 기준. 수정주가라 배당·분할 전의 실제 거래 가격과 다를 수 있습니다"
    >
      {ends.map(([name, price, day, distance]) => (
        <span key={name}>
          {name} <b>{formatPrice(price, precision)}</b>{" "}
          <small>
            {day}
            {distance != null && ` · 종가는 ${distanceText(distance)}`}
          </small>
        </span>
      ))}
    </p>
  );
}

const distanceText = (ratio: number) =>
  ratio === 0 ? "같음" : `${formatPercent(Math.abs(ratio))} ${ratio > 0 ? "위" : "아래"}`;
