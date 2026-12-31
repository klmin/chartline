import { useQuery } from "@tanstack/react-query";

import { quoteQueries } from "@/lib/api/quotes";
import type { OverviewQuote } from "@/lib/market-overview";

/** 지수 → 그 지수를 그대로 따라가는 ETF. 나스닥 종합은 거의 같은 지수의 ETF 가 작아 두지 않는다 */
const TRACKERS: Readonly<Record<string, string>> = {
  "^GSPC": "SPY",
  "^NDX": "QQQ",
  "^DJI": "DIA",
  "^RUT": "IWM",
};
const CODES = Object.values(TRACKERS);

/** 프리마켓·애프터마켓에 지수의 카드에 보일 ETF 의 시세. 곁들이는 값이라 받지 못하면 비운다 */
export function useIndexExtended(): ReadonlyMap<string, { code: string; quote: OverviewQuote }> {
  const { data, isError } = useQuery(quoteQueries.symbols(CODES));
  const shown = new Map<string, { code: string; quote: OverviewQuote }>();
  if (isError || !data) return shown;
  for (const [index, code] of Object.entries(TRACKERS)) {
    const quote = data.items.find((item) => item.code === code)?.quote;
    if (quote?.extended) shown.set(index, { code, quote });
  }
  return shown;
}
