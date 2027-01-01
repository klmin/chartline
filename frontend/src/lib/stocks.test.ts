import { expect, it } from "vitest";

import { countryOf } from "./symbol-name";
import { findStock, STOCKS, stockTitle } from "./stocks";

it("종목마다 주소와 설명이 다르고, 주소는 한 번 정하면 바뀌지 않는 꼴이다", () => {
  const unique = (values: readonly string[]) => new Set(values).size;
  expect(unique(STOCKS.map(({ slug }) => slug))).toBe(STOCKS.length);
  expect(unique(STOCKS.map(({ about }) => about))).toBe(STOCKS.length);
  for (const { slug, code, about } of STOCKS) {
    expect(slug).toMatch(countryOf(code) === "KR" ? /^\d{6}$/ : /^[A-Z]+(-[A-Z])?$/);
    expect(about.length).toBeGreaterThan(20);
  }
});

it("주소로 종목을 찾고, 이름이 곧 티커면 한 번만 적는다", () => {
  expect(findStock("247540")?.code).toBe("247540.KQ");
  expect(findStock("005930.KS")).toBeUndefined();
  expect(stockTitle(findStock("005930")!)).toBe("삼성전자(005930)");
  expect(stockTitle(findStock("AMD")!)).toBe("AMD");
});
