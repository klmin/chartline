import type { Chart } from "@/lib/api/chart";
import { TREND_COLORS } from "@/lib/market-overview";
import { formatPercent, formatPrice } from "@/lib/price-lines";
import { cssColor } from "@/lib/theme";

/** 52주 최저와 최고 사이에서 현재가가 어디쯤인지 */
export function YearRange({
  range: { high, high_date, low, low_date },
  close,
  precision,
}: {
  range: NonNullable<Chart["year_range"]>;
  /** 현재가 */
  close: number | undefined;
  precision: number;
}) {
  const end = (name: string, price: number, day: string, color = TREND_COLORS.up) => (
    <span className="end">
      {name} <b style={{ color: color && cssColor(color) }}>{formatPrice(price, precision)}</b>{" "}
      <small>
        {day}
        {close !== undefined && price > 0 && (
          <>
            {" "}
            <span className="nowrap">현재가는 {distanceText(close / price - 1)}</span>
          </>
        )}
      </small>
    </span>
  );
  const at = close === undefined || high <= low ? undefined : (close - low) / (high - low);
  return (
    <p className="year-range">
      {end("52주 최저", low, low_date, TREND_COLORS.down)}
      {at !== undefined && (
        <span className="track" aria-hidden="true">
          <i style={{ left: `${at * 100}%` }} />
        </span>
      )}
      {end("52주 최고", high, high_date)}
      <small className="muted">
        {at !== undefined && "막대의 세로선이 현재가 · "}일봉의 고가·저가(수정주가) 기준
      </small>
    </p>
  );
}

const distanceText = (ratio: number) =>
  ratio === 0 ? "같음" : `${formatPercent(Math.abs(ratio))} ${ratio > 0 ? "위" : "아래"}`;
