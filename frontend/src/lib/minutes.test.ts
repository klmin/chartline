import { expect, it } from "vitest";

import { ascending, barText, clockText, wallClock } from "./minutes";

const BAR = { t: "2026-12-31T09:30:00-05:00", o: 1000, h: 1200, l: 900, c: 1100, v: 12345.4 };

it("보는 곳의 시간대와 상관없이 거래소의 시각을 쓴다", () => {
  expect(new Date(wallClock(BAR) * 1000).toISOString()).toBe("2026-12-31T09:30:00.000Z");
  expect(clockText(BAR.t)).toBe("12. 31. 09:30");
  expect(clockText("2027-01-04T00:05:00Z")).toBe("1. 4. 00:05");
});

it("봉의 값을 한 줄로 적고 모르는 거래량은 뺀다", () => {
  const price = (value: number) => `${value}원`;
  expect(barText(BAR, price)).toBe(
    "12. 31. 09:30 · 시가 1000원 · 고가 1200원 · 저가 900원 · 종가 1100원 · 거래량 12,345",
  );
  expect(barText({ ...BAR, v: null }, price)).not.toContain("거래량");
});

it("거래소의 시계가 되돌아간 봉은 뺀다", () => {
  const at = (t: string) => ({ ...BAR, t: `2026-11-01T${t}` });
  const bars = [at("01:00:00-04:00"), at("01:00:00-05:00"), at("02:00:00-05:00")];
  expect(ascending(bars)).toEqual([bars[0], bars[2]]);
});
