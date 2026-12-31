const COUNTRIES = [
  { country: "KR", code: /\.(KS|KQ)$/ },
  { country: "JP", code: /\.T$/ },
  { country: "HK", code: /\.HK$/ },
  { country: "US", code: /^[A-Z]+(-[A-Z]{1,3})?$/ }, // AAPL, BRK-B. 코인(BTC-USD)은 아래에서 뺀다
] as const;
const COIN = /-(USD|KRW|EUR|JPY|GBP)$/;

export const isCoin = (code: string) => COIN.test(code);

/** 상장한 나라. 코인·지수·선물·환율과 모르는 거래소는 undefined */
export const countryOf = (code: string) =>
  isCoin(code) ? undefined : COUNTRIES.find((c) => c.code.test(code))?.country;

/** 이름 아래에 적을 짧은 코드: 005930, AAPL, BTC. 지수·선물·환율·금리의 코드(^GSPC, 000001.SS, CL=F, US2Y)는 뜻이 없어 적지 않는다 */
export function tickerText(code: string): string | undefined {
  if (/[=^]|^DX-Y|^US\d+Y|^000001\.SS$/.test(code)) return undefined;
  return code.replace(/\.(KS|KQ)$|-USD$/, "");
}
