import { HK, JP, KR, US } from "country-flag-icons/react/3x2";
import type { ReactElement } from "react";

const droplet = (
  <svg viewBox="0 0 24 24" fill="currentColor">
    <path d="M12 2.5C8 8 5 11.6 5 15a7 7 0 0 0 14 0c0-3.4-3-7-7-12.5Z" />
  </svg>
);
const flame = (
  <svg viewBox="0 0 24 24" fill="currentColor">
    <path d="M13 2c.6 4-4.5 6.4-6.2 10.2A6.6 6.6 0 0 0 12.6 22 6.6 6.6 0 0 0 19 15.4c0-2.6-1.3-4.4-2.7-6-.3 1.5-1 2.4-2 3C14.9 8.6 15.2 5 13 2Z" />
  </svg>
);
const pulse = (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
    <path d="M2 12h5l3-8 4 16 3-8h5" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

// 그림은 모두 장식이다. 이름이 옆에 있어 화면 읽기 프로그램에는 알리지 않는다
const flag = (Flag: typeof US) => <Flag aria-hidden className="market-icon flag" />;
const shape = (svg: ReactElement, color: string) => (
  <span aria-hidden className="market-icon" style={{ background: color }}>
    {svg}
  </span>
);
/** 글자는 CSS 로 넣는다: 복사하거나 읽을 때 이름에 섞이지 않는다 */
const badge = (text: string, color: string) => (
  <span aria-hidden className="market-icon" style={{ background: color }} data-text={text} />
);

/** 국기는 이모지로 쓰지 않는다 — 윈도우는 국기 이모지 대신 "US" 같은 글자를 그린다 */
const ICONS = new Map<string, ReactElement>([
  ["^GSPC", flag(US)],
  ["^IXIC", flag(US)],
  ["^DJI", flag(US)],
  ["^RUT", flag(US)],
  ["^VIX", shape(pulse, "#7c3aed")],
  ["^KS11", flag(KR)],
  ["^KQ11", flag(KR)],
  ["^N225", flag(JP)],
  ["^HSI", flag(HK)],
  ["KRW=X", badge("₩", "#0f766e")],
  ["DX-Y.NYB", badge("$", "#15803d")],
  ["US2Y", badge("2Y", "#475569")],
  ["^TNX", badge("10Y", "#475569")],
  ["US20Y", badge("20Y", "#475569")],
  ["^TYX", badge("30Y", "#475569")],
  ["US10Y-US2Y", badge("Δ", "#475569")],
  ["CL=F", shape(droplet, "#475569")],
  ["BZ=F", shape(droplet, "#0f766e")],
  ["NG=F", shape(flame, "#2563eb")],
  ["GC=F", badge("Au", "#a16207")],
  ["SI=F", badge("Ag", "#64748b")],
  ["HG=F", badge("Cu", "#9a3412")],
  ["BTC-USD", badge("₿", "#c2640c")],
  ["ETH-USD", badge("Ξ", "#4f5fbf")],
  ["SOL-USD", badge("S", "#7c3aed")],
  ["XRP-USD", badge("X", "#475569")],
]);

/** 시황 항목의 그림. 모르는 종목은 그리지 않는다 */
export function MarketIcon({ code }: { code: string }) {
  return ICONS.get(code) ?? null;
}
