import { returnText } from "@/lib/compare";
import { moneyText } from "@/lib/holdings";
import { TREND_COLORS } from "@/lib/market-overview";
import { cssColor } from "@/lib/theme";

/** 손익 금액과 비율: "+1,200원 (+4.2%)" */
export function Gain({ code, gain, ratio }: { code: string; gain: number; ratio: number }) {
  const color = TREND_COLORS[gain > 0 ? "up" : gain < 0 ? "down" : "flat"];
  return (
    <span style={{ color: color && cssColor(color) }}>
      {moneyText(code, gain, true)} <small>({returnText(ratio)})</small>
    </span>
  );
}
