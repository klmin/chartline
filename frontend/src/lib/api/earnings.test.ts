import { expect, it } from "vitest";

import { earningsQueries, type EarningsSchedule } from "./earnings";

const item = { code: "AAPL", next: null, failed: false, ex_dividend: null };

it.each([
  ["success", { ex_dividend_failed: false }, 3_600_000],
  ["success", { ex_dividend_failed: true }, 300_000],
  ["success", { failed: true, ex_dividend_failed: false }, 300_000],
  ["error", { ex_dividend_failed: false }, 300_000],
])("받지 못한 것이 있으면 곧 다시 묻는다(%s %o)", (status, changes, expected) => {
  const data: EarningsSchedule = {
    source: "x",
    items: [{ ...item, ...changes }],
  };
  const { refetchInterval } = earningsQueries.schedule(["AAPL"]);
  expect(refetchInterval({ state: { status, data } })).toBe(expected);
});
