import { expect, it } from "vitest";

import type { Financials } from "@/lib/api/feeds";

import { growthText, periodText, ratioItems } from "./financials";

const NOTHING = { revenue: null, operating: null, net: null };
const period = (kind: "q1" | "half" | "q3" | "year") => ({
  year: 2026,
  kind,
  results: NOTHING,
  growth: NOTHING,
});

it("기간을 적는다", () => {
  expect([periodText(period("year")), periodText(period("q3"))]).toEqual([
    "2026년",
    "2026년 3분기까지",
  ]);
});

it.each([
  [0.123, "+12%"],
  [-0.3, "-30%"],
  [-0.001, "0%"],
  [-12.5, "-1,250%"],
  [9.99, "+999%"],
  [14, "15배"],
])("%s → %s", (growth, text) => expect(growthText(growth)).toBe(text));

const data = (fields: Partial<Financials>) =>
  ({ per: null, pbr: null, roe: null, debt_ratio: null, trailing: null, ...fields }) as Financials;

it("모르는 비율은 뺀다", () => {
  expect(ratioItems(data({}))).toEqual([]);
  expect(ratioItems(data({ per: 12.34, roe: 0.0876 }))).toEqual([
    { name: "PER", value: "12.3배" },
    { name: "ROE", value: "8.8%" },
  ]);
});

it("적자면 PER 대신 적자라고 한다. 시가총액을 모르면 말하지 않는다", () => {
  const trailing = { ...NOTHING, net: -5 };
  expect(ratioItems(data({ pbr: 1, trailing }))[0]).toEqual({ name: "PER", value: "적자" });
  expect(ratioItems(data({ trailing }))).toEqual([]);
});
