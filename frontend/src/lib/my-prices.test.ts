import { describe, expect, it } from "vitest";

import {
  addPrice,
  gapText,
  MY_PRICES_MAX,
  myPriceNotes,
  nearestText,
  parseMyPrices,
  removePrice,
} from "./my-prices";

const at = (price: number, memo = "") => ({ price, memo });

describe("parseMyPrices", () => {
  it("형식이 틀린 종목과 가격을 버리고 높은 가격부터 둔다", () => {
    const stored = {
      AAPL: [
        at(100),
        at(300, " 목표 "),
        at(-1),
        at(NaN),
        { price: "5", memo: "" },
        { price: 5 },
        null,
      ],
      "bad code": [at(1)],
      MSFT: "x",
      TSLA: [],
    };
    expect(parseMyPrices(stored)).toEqual({ AAPL: [at(300, "목표"), at(100)] });
    for (const broken of [null, "x", 3, []]) expect(parseMyPrices(broken)).toEqual({});
  });
});

describe("addPrice·removePrice", () => {
  it("같은 가격은 메모만 바꾸고, 다른 종목은 그대로 둔다", () => {
    const all = addPrice({ MSFT: [at(1)] }, "AAPL", at(100, "산 가격"));
    expect(addPrice(all, "AAPL", at(100, "목표"))).toEqual({
      MSFT: [at(1)],
      AAPL: [at(100, "목표")],
    });
    expect(removePrice(all, "AAPL", 100)).toEqual({ MSFT: [at(1)] });
    expect(removePrice(all, "NONE", 100)).toEqual(all);
  });

  it("종목마다 개수를 넘으면 더 넣지 않는다", () => {
    const full = { AAPL: Array.from({ length: MY_PRICES_MAX }, (_, i) => at(i + 1)) };
    expect(addPrice(full, "AAPL", at(99)).AAPL).toHaveLength(MY_PRICES_MAX);
    expect(addPrice(full, "AAPL", at(99)).AAPL).not.toContainEqual(at(99));
  });
});

describe("표시", () => {
  it("지금 가격에서 떨어진 비율을 적는다", () => {
    expect(gapText(at(110), 100)).toBe("+10.0%");
    expect(gapText(at(95), 100)).toBe("-5.0%");
    expect(gapText(at(99.99), 100)).toBe("0.0%");
    expect(gapText(at(10), -37)).toBe("–");
  });

  it("가장 가까운 가격을 고른다", () => {
    const prices = [at(80000, "목표"), at(60000)];
    expect(nearestText(prices, 75000, 0)).toBe("목표 80,000까지 +6.7%");
    expect(nearestText(prices, 61000, 0)).toBe("내 가격 60,000까지 -1.6%");
    expect(nearestText([], 61000, 0)).toBeUndefined();
  });

  it("그림에는 직접 적은 값이라고 적는다", () => {
    expect(myPriceNotes([at(80000, "목표"), at(60000)], 0)).toEqual([
      "내 가격선(직접 적은 값): 목표 80,000, 내 가격 60,000",
    ]);
    expect(myPriceNotes([], 0)).toEqual([]);
  });
});
