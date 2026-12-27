import type { ComparedSymbol } from "@/lib/api/compare";

/** 서버가 한 번에 받는 종목 수(services/compare.py) */
export const MAX_COMPARED = 5;

/** 주소의 codes. 빈 조각과 중복을 빼고 앞에서부터 센다 */
export function parseCodes(text: string | null): string[] {
  const codes = (text ?? "").split(",").map((code) => code.trim().toUpperCase());
  return [...new Set(codes.filter(Boolean))].slice(0, MAX_COMPARED);
}

export function compareHref(codes: readonly string[]) {
  return { pathname: "/compare", query: codes.length > 0 ? { codes: codes.join(",") } : {} };
}

/** 그날의 수익률. 그날 쉰 종목은 바로 앞 거래일의 값. day 가 없으면 마지막 값 */
export function returnAt(points: ComparedSymbol["points"], day?: string): number | undefined {
  return (day === undefined ? points.at(-1) : points.findLast(({ t }) => t <= day))?.v;
}

/** +12.3%, -4.5% */
export function returnText(ratio: number): string {
  const percent = (ratio * 100).toFixed(1);
  return `${Number(percent) > 0 ? "+" : ""}${Number(percent) === 0 ? "0.0" : percent}%`;
}
