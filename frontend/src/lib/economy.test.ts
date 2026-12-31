import { expect, it } from "vitest";

import { periodText, rangeText, valueText } from "./economy";

it("기준 달과 분기를 적는다", () => {
  expect(periodText("2026-11-01", "month")).toBe("2026년 11월");
  expect(
    ["01", "04", "07", "10"].map((month) => periodText(`2026-${month}-01`, "quarter")),
  ).toEqual(["2026년 1분기", "2026년 2분기", "2026년 3분기", "2026년 4분기"]);
});

it("단위에 맞춰 적고, 모르면 비운다", () => {
  expect(valueText(3.7, "percent")).toBe("3.7%");
  expect(valueText(-0.1, "percent")).toBe("-0.1%");
  expect(valueText(-6, "thousand")).toBe("-0.6만 명");
  expect(valueText(1144, "thousand")).toBe("+114.4만 명");
  expect(valueText(0, "thousand")).toBe("0만 명");
  expect(valueText(null, "percent")).toBe("–");
  expect(valueText(undefined, "percent")).toBe("–");
  expect(rangeText(4, 4.25)).toBe("4.00~4.25%");
});
