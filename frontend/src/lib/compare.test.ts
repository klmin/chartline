import { describe, expect, it } from "vitest";

import { compareHref, parseCodes, returnAt, returnText } from "./compare";

describe("parseCodes", () => {
  it("빈 조각·중복을 빼고 다섯 개까지만 쓴다", () => {
    expect(parseCodes(null)).toEqual([]);
    expect(parseCodes(" aapl,,AAPL,005930.ks")).toEqual(["AAPL", "005930.KS"]);
    expect(parseCodes("A,B,C,D,E,F")).toHaveLength(5);
  });
  it("주소로 만들었다 되돌려도 같다", () => {
    expect(compareHref(["A", "B"]).query).toEqual({ codes: "A,B" });
    expect(compareHref([]).query).toEqual({});
  });
});

it("쉰 날은 앞 거래일의 수익률이다", () => {
  const points = [
    { t: "2026-12-10", v: 0 },
    { t: "2026-12-14", v: 0.1 },
  ];
  expect(returnAt(points)).toBe(0.1);
  expect(returnAt(points, "2026-12-11")).toBe(0);
  expect(returnAt(points, "2026-12-09")).toBeUndefined();
});

it("수익률에 부호를 붙인다", () => {
  expect([0.1234, -0.05, 0, -0.0001].map(returnText)).toEqual(["+12.3%", "-5.0%", "0.0%", "0.0%"]);
});
