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

/**
 * 그림에 적을 글자. 미국 종목과 코인은 한글 이름의 첫 글자로는 알아보기 어려워 티커를 네 글자까지 적는다: NVDA, BRK, DOGE.
 * 그 밖에는 이름의 첫 글자이고, 영문 약자로 시작하면 약자다: 삼, SK
 */
export function iconText(code: string, name: string): string {
  if (isCoin(code) || countryOf(code) === "US") return code.split("-")[0]!.slice(0, 4);
  return /^[A-Z]{2,3}(?![A-Za-z])/.exec(name)?.[0] ?? [...name][0]?.toUpperCase() ?? "";
}

/** 검색 결과와 차트 제목에 적을 전체 코드. 지수·선물·환율·금리의 코드(^GSPC, 000001.SS, CL=F, US2Y)는 뜻이 없어 적지 않는다 */
export const codeText = (code: string): string | undefined =>
  /[=^]|^DX-Y|^US\d+Y|^000001\.SS$/.test(code) ? undefined : code;

/** 이름 아래에 적을 짧은 코드: 005930, AAPL, BTC */
export function tickerText(code: string): string | undefined {
  return codeText(code)?.replace(/\.(KS|KQ)$|-USD$/, "");
}
