import { returnText } from "@/lib/compare";
import { TREND_COLORS } from "@/lib/market-overview";
import { cssColor } from "@/lib/theme";

/** 부호와 색을 붙인 비율. 모르면 – */
export function RateText({ value }: { value: number | null }) {
  if (value === null) return "–";
  const text = returnText(value);
  const color = TREND_COLORS[text.startsWith("+") ? "up" : text.startsWith("-") ? "down" : "flat"];
  return <span style={{ color: color && cssColor(color) }}>{text}</span>;
}
