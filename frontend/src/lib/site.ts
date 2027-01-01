import type { Metadata } from "next";

export const SITE_URL = "https://chart.klmin.dev";
export const SITE_NAME = "chartline";

/** 검색에 내보내는 화면. 여기에 한 줄을 넣으면 사이트맵에도 들어간다. 종목마다 주소가 다른 차트와 비교는 넣지 않는다(ADR 0046). 종목 화면은 stocks.ts 에 있다 */
export const PAGES = {
  "/": {
    title: "chartline - 지지선, 저항선, 분할매수 가격을 보는 주식 차트",
    description:
      "국내·미국 주식 차트에 지지선, 저항선, 매물대, 분할매수 가격을 그려 줍니다. 코스피, 나스닥, 환율, 미국 국채 금리, 원자재, 코인 시세도 한눈에 봅니다.",
  },
  "/sectors": {
    title: "미국 업종지수와 대표 ETF 등락",
    description:
      "S&P 500 업종별 등락과 업종, 테마, 배당, 채권, 원자재 대표 ETF 의 수익률, RSI, 50일선과의 거리를 봅니다. 레버리지·인버스 ETF 와 시장 폭도 함께 봅니다.",
  },
  "/ranking": {
    title: "미국·국내 주식 거래대금, 거래량, 시가총액 순위",
    description:
      "미국과 국내 주식의 거래대금, 거래량, 시가총액 상위 100개를 현재가, 등락률과 함께 봅니다. 종목을 누르면 차트로 이어집니다.",
  },
  "/stocks": {
    title: "주요 종목 - 국내·미국 주식과 ETF",
    description:
      "삼성전자, SK하이닉스, 엔비디아, 애플, SCHD 처럼 많이 찾는 국내·미국 주식과 ETF 를 업종별로 모았습니다. 종목마다 어떤 회사인지와 시세, 배당, 실적 발표일을 봅니다.",
  },
  "/calendar": {
    title: "증시 일정 달력 - CPI, 고용, FOMC 발표일과 휴장일",
    description:
      "미국 CPI, PPI, 고용, GDP, PCE 발표와 FOMC 금리 결정, 한국과 미국 증시 휴장일을 월 달력으로 봅니다. 최근 발표 값과 그 전 값도 함께 봅니다.",
  },
  "/risk": {
    title: "하이일드 스프레드, VIX, 미국 장단기 금리차",
    description:
      "시장이 불안한지 보여 주는 하이일드 스프레드, VIX, 미국 10년-2년 금리차의 최근 1년 흐름과 뜻을 봅니다.",
  },
  "/about": {
    title: "소개",
    description:
      "chartline 이 무엇을 보여 주는지, 지지선과 매수 가격을 어떻게 계산하는지, 시세는 어디에서 받는지 설명합니다.",
  },
  "/privacy": {
    title: "개인정보 처리방침",
    description:
      "chartline 이 무엇을 왜 보관하고 언제 지우는지, 다른 곳에 무엇이 전달되는지 적었습니다.",
  },
} as const satisfies Record<string, { title: string; description: string }>;

export type PagePath = keyof typeof PAGES;

export const pageMetadata = (path: PagePath) => metadataOf(path, PAGES[path]);

/** 검색에 내보내는 화면의 제목, 설명, 대표 주소 */
export function metadataOf(
  path: string,
  { title, description }: { title: string; description: string },
): Metadata {
  return {
    title: path === "/" ? { absolute: title } : title,
    description,
    alternates: { canonical: path },
    // 하위 화면이 openGraph 를 적으면 위의 것을 통째로 대신해, 같은 값을 함께 적는다
    openGraph: {
      type: "website",
      locale: "ko_KR",
      siteName: SITE_NAME,
      url: path,
      title,
      description,
      images: [{ url: "/og.png", width: 1200, height: 630, alt: "chartline 주식 차트" }],
    },
    twitter: { card: "summary_large_image" },
  };
}
