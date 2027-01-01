import type { MarketSymbol } from "@/lib/api/symbols";
import type { MinuteChart } from "@/lib/api/minutes";
import type { LiveChart } from "@/lib/live-chart";

/** 되돌린 옛 서버는 지표를 주지 않는다. 봉은 그린다 */
const NO_INDICATORS: LiveChart["indicators"] = {
  ma: {},
  ema: {},
  bb: null,
  volume_ma: {},
  rsi: null,
  macd: null,
  stoch: null,
  atr: null,
  ichimoku: null,
};

const NO_DIVIDENDS: LiveChart["dividends"] = []; // 매번 새로 만들면 차트를 다시 그린다

/** 분봉을 일봉과 같은 차트로 그리게 바꾼다. 봉의 시각은 시차를 뗀 거래소의 시계(YYYY-MM-DDTHH:mm)다 */
export const minuteChart = (
  symbol: MarketSymbol,
  { source, minutes, bars, indicators = NO_INDICATORS, vwap }: MinuteChart,
  { showVwap }: { showVwap: boolean },
): LiveChart => ({
  symbol,
  source,
  indicators,
  ...(showVwap && vwap && { vwap }),
  interval: `${minutes}m`,
  adjusted: false,
  candles: bars.map((bar) => ({ ...bar, t: bar.t.slice(0, 16) })),
  lines: [],
  missing: [],
  dividends: NO_DIVIDENDS,
  turnover: null,
  year_range: null,
});
