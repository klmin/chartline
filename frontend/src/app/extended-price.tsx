import {
  changeText,
  type OverviewQuote,
  SESSIONS,
  timeText,
  TREND_COLORS,
} from "@/lib/market-overview";
import { formatPrice, pricePrecision } from "@/lib/price-lines";
import { cssColor } from "@/lib/theme";

/** 프리마켓이나 애프터마켓의 가격과 정규장 종가 대비 등락. 정규장 값과 섞이지 않게 따로 보인다 */
export function ExtendedPrice({
  code,
  quote,
  changeOnly = false,
}: {
  code: string;
  quote: OverviewQuote;
  /** 다른 종목의 카드에 등락만 빌려 보인다. 가격은 뜻이 달라 종목 코드를 적는다 */
  changeOnly?: boolean;
}) {
  const { session, extended } = quote;
  if (!session || !extended) return null;
  const change = changeText("price", { change: null, change_rate: extended.change_rate });
  const color = change ? TREND_COLORS[change.trend] : undefined;
  return (
    <span className="extended">
      <b>{SESSIONS[session]}</b>{" "}
      <span>
        {changeOnly ? code : formatPrice(extended.price, pricePrecision(code, extended.price))}
      </span>{" "}
      <span className="change" style={{ color: color && cssColor(color) }}>
        {change?.text}
      </span>{" "}
      <small>
        <time dateTime={extended.at}>{timeText(extended.at)}</time>
      </small>
    </span>
  );
}
