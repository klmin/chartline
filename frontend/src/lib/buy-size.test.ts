// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";

import { buySizes, lossLimits, quantityText, setLossLimit } from "./buy-size";
import type { PriceLine } from "./price-lines";

const line = (price: number, quantity_per_loss: number | null) =>
  ({ price, quantity_per_loss }) as PriceLine;
const quantities = (code: string, limit: number, ...lines: PriceLine[]) =>
  buySizes(lines, code, limit).map(({ quantity }) => quantity);

afterEach(() => localStorage.clear());

describe("buySizes", () => {
  it("주식은 한 주 아래를 버리고 높은 가격부터 적는다", () => {
    // 60,000 에 사서 57,000 에 손절하면 한 주에 3,000 을 잃는다
    const [first, second, ...rest] = buySizes(
      [line(57000, null), line(50000, 1 / 7000), line(60000, 1 / 3000)],
      "005930.KS",
      100_000,
    );
    expect(first).toMatchObject({ quantity: 33, cost: 1_980_000 });
    expect(second).toMatchObject({ quantity: 14, cost: 700_000 });
    expect(rest).toEqual([]);
    expect(quantities("AAPL", 1, line(60, 1 / 3))).toEqual([0]);
  });

  it("부동소수 오차로 한 주를 잃지 않는다", () => {
    for (let loss = 1; loss <= 2000; loss++)
      expect(quantities("AAPL", loss * 7, line(1, 1 / loss))).toEqual([7]);
  });

  it("코인은 소수로 산다", () => {
    expect(quantities("BTC-USD", 100, line(90000, 1 / 4500))).toEqual([0.02222222]);
    expect(quantityText("BTC-USD", 0.02222222)).toBe("0.02222222개");
    expect(quantityText("AAPL", 1234)).toBe("1,234주");
  });
});

describe("lossLimits", () => {
  it("통화마다 두고, 비우거나 틀린 값은 버린다", () => {
    lossLimits.update((all) => setLossLimit(all, "원", 100000));
    lossLimits.update((all) => setLossLimit(all, "달러", 50));
    expect(lossLimits.current().value).toEqual({ 원: 100000, 달러: 50 });
    for (const bad of [0, -1, NaN]) expect(setLossLimit({ 원: 1 }, "원", bad)).toEqual({});
    localStorage.setItem("chartline.loss-limits", '{"원":"1","달러":2}');
    expect(lossLimits.current().value).toEqual({ 달러: 2 });
  });
});
