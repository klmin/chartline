import { expect, test } from "vitest";

import { quoteQueries } from "./quotes";

test.each([
  ["success", false, 3_600_000],
  ["success", true, 300_000], // 서버가 그 종목을 받지 못했다
  ["error", false, 300_000], // 요청이 실패하면 앞의 정상 값이 남아 있다
])("asks for the standings again sooner after a failure (%s, %s)", (status, failed, expected) => {
  const data = new Map([["A", { code: "A", standing: null, failed }]]);
  expect(quoteQueries.standings(["A"]).refetchInterval({ state: { status, data } })).toBe(expected);
});
