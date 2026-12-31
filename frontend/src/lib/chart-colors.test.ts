import { expect, it } from "vitest";

import { CHART_COLORS } from "./chart-colors";
import { TREND_COLORS } from "./market-overview";
import { LINE_KINDS } from "./price-lines";

/** lightweight-charts 는 이름표 바탕의 이 값이 160 을 넘어야 검은 글자를 쓴다 */
function gray(hex: string) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as [
    number,
    number,
    number,
  ];
  return 0.199 * r + 0.687 * g + 0.114 * b;
}

/** WCAG 명암비 */
function contrast(a: string, b: string) {
  const luminance = (hex: string) => {
    const [r, g, b] = [1, 3, 5].map((i) => {
      const v = parseInt(hex.slice(i, i + 2), 16) / 255;
      return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
    }) as [number, number, number];
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const [dark, light] = [luminance(a), luminance(b)].toSorted((x, y) => x - y) as [number, number];
  return (light + 0.05) / (dark + 0.05);
}

it.each(["light", "dark"] as const)(
  "%s 화면의 오르내림 색은 표와 같고 바탕에서 읽힌다",
  (theme) => {
    const { up, down, background } = CHART_COLORS[theme];
    expect([up, down]).toEqual([TREND_COLORS.up![theme], TREND_COLORS.down![theme]]);
    expect(contrast(up, background)).toBeGreaterThan(4.5);
    expect(contrast(down, background)).toBeGreaterThan(4);
  },
);

it("어두운 화면의 이름표는 바탕이 밝아 검은 글자가 나온다. 오른 날의 종가만 어두운 빨강에 흰 글자다", () => {
  const { upLabel, down, lines, band, volumeAverage, rsi, fast, slow } = CHART_COLORS.dark;
  const labels = [down, ...lines, band, volumeAverage, rsi, fast, slow];
  const kinds = Object.values(LINE_KINDS).map(({ color }) => color.dark);
  expect([...labels, ...kinds].filter((color) => gray(color) <= 160)).toEqual([]);
  expect(gray(upLabel)).toBeLessThanOrEqual(160);
  expect(contrast(upLabel, "#ffffff")).toBeGreaterThan(4.5);
});
