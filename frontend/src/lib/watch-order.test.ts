// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";

import { sortByChange, watchOrder } from "./watch-order";

const item = (code: string, change_rate: number | null, unit: "price" | "percent" = "price") =>
  [
    code,
    { code, unit, day: null, quote: { price: 1, change: null, change_rate, at: "" } },
  ] as const;
const found = new Map([
  item("A", 0.01),
  item("B", null),
  item("C", -0.02),
  item("D", 0.03),
  item("E", 0.01),
  item("G", 0.05, "percent"), // 화면에는 bp 로 나온다
]);
const items = [..."ABCGDEF"].map((code) => ({ code }));
const sorted = (order: "mine" | "up" | "down") =>
  sortByChange(items, order, found)
    .map(({ code }) => code)
    .join("");

afterEach(() => localStorage.clear());

describe("sortByChange", () => {
  it("등락률로 줄 세우고, 모르는 종목과 금리는 뒤에, 같으면 내 순서로 둔다", () => {
    expect(sorted("mine")).toBe("ABCGDEF");
    expect(sorted("up")).toBe("DAECBGF");
    expect(sorted("down")).toBe("CAEDBGF");
  });
});

describe("watchOrder", () => {
  it("모르는 값이 저장돼 있으면 내 순서다", () => {
    localStorage.setItem("chartline.watch-order", '"up"');
    expect(watchOrder.current().value).toBe("up");
    localStorage.setItem("chartline.watch-order", '"zzz"');
    expect(watchOrder.current().value).toBe("mine");
  });
});
