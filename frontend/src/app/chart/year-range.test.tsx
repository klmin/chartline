// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import { YearRange } from "./year-range";

afterEach(cleanup);

const mark = (close: number | undefined, low = 100, high = 200) => {
  const range = { high, high_date: "2026-01-02", low, low_date: "2026-07-01" };
  const { container } = render(
    <YearRange range={{ ...range, from_high: 0, from_low: 0 }} close={close} precision={2} />,
  );
  return container.querySelector("i")?.style.left;
};

it("52주 최저는 왼쪽 끝, 최고는 오른쪽 끝이다", () => {
  expect([100, 125, 200].map((close) => mark(close))).toEqual(["0%", "25%", "100%"]);
});

it("최고가는 빨강, 최저가는 파랑으로 적는다", () => {
  mark(125);
  const colors = ["200.00", "100.00"].map((text) => screen.getByText(text).style.color);
  expect(colors[0]).toContain("rgb(224, 49, 49)");
  expect(colors[1]).toContain("rgb(28, 126, 214)");
});

it("최고와 최저가 같거나 종가를 모르면 막대를 두지 않는다", () => {
  expect([mark(100, 100, 100), mark(undefined)]).toEqual([undefined, undefined]);
});
