import { DIRECT } from "@/lib/visits";

const PAGES: Record<string, string> = {
  "/": "시황",
  "/chart": "차트",
  "/compare": "종목 비교",
  "/sectors": "업종",
};

/** 이름을 정하지 않은 화면은 주소로 보인다 */
export const pageName = (path: string) => PAGES[path] ?? path;

export const sourceName = (source: string) => (source === DIRECT ? "직접 입력·즐겨찾기" : source);

const regions = new Intl.DisplayNames(["ko"], { type: "region" });

export const countryName = (code: string) => (code === "ZZ" ? "모름" : (regions.of(code) ?? code));
