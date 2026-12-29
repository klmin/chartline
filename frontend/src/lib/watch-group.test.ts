// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";

import { groupOf, groupsIn, watchGroup } from "./watch-group";

const keys = (...codes: string[]) => groupsIn(codes.map((code) => ({ code }))).map((g) => g.key);

afterEach(() => localStorage.clear());

describe("watch-group", () => {
  it.each([
    ["005930.KS", "kr"],
    ["035720.KQ", "kr"],
    ["AAPL", "us"],
    ["BRK-B", "us"],
    ["BTC-USD", "coin"],
    ["BTC-KRW", "coin"],
    ["^KS11", "etc"],
    ["CL=F", "etc"],
    ["7203.T", "etc"],
    ["US10Y-US2Y", "etc"],
  ])("%s 는 %s", (code, group) => {
    expect(groupOf(code)).toBe(group);
  });

  it("종목이 든 묶음만 고를 수 있고, 한 묶음뿐이면 나누지 않는다", () => {
    expect(keys("BTC-USD", "005930.KS", "ETH-USD")).toEqual(["all", "kr", "coin"]);
    expect(keys("AAPL", "MSFT")).toEqual([]);
    expect(keys()).toEqual([]);
  });

  it("모르는 값이 저장돼 있으면 전체다", () => {
    localStorage.setItem("chartline.watch-group", '"coin"');
    expect(watchGroup.current().value).toBe("coin");
    localStorage.setItem("chartline.watch-group", '"zzz"');
    expect(watchGroup.current().value).toBe("all");
  });
});
