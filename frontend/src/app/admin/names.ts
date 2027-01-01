import type { components } from "@/lib/api/generated/schema";
import { DIRECT } from "@/lib/visits";

const PAGES: Record<components["schemas"]["Page"], string> = {
  "/": "시황",
  "/chart": "차트",
  "/compare": "종목 비교",
  "/sectors": "업종",
  "/ranking": "순위",
  "/stocks": "주요 종목",
  "/stocks/[slug]": "종목 화면",
  "/calendar": "일정",
  "/risk": "위험 지표",
  "/community": "커뮤니티",
  "/community/post": "커뮤니티 글",
  "/community/write": "글쓰기",
  "/about": "소개",
  "/privacy": "개인정보 처리방침",
  기타: "기타",
};

/** 나중에 없앤 화면은 주소로 보인다 */
export const pageName = (path: string) => (PAGES as Record<string, string>)[path] ?? path;

export const sourceName = (source: string) => (source === DIRECT ? "직접 입력·즐겨찾기" : source);

const regions = new Intl.DisplayNames(["ko"], { type: "region" });

export const countryName = (code: string) => (code === "ZZ" ? "모름" : (regions.of(code) ?? code));
