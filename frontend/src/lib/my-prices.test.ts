import { describe, expect, it } from "vitest";

import {
  addPrice,
  cardNote,
  gapText,
  isReached,
  MY_PRICES_MAX,
  myPriceNotes,
  myPriceText,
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

it("소수 여섯째 자리까지 두고, 가까운 가격을 하나로 합치지 않는다", () => {
  const all = addPrice(addPrice({}, "X", at(1.0891)), "X", at(1.0862));
  expect(all.X).toEqual([at(1.0891), at(1.0862)]);
  expect(addPrice({}, "X", at(0.1 + 0.2)).X).toEqual([at(0.3)]);
  expect(addPrice({}, "X", at(1e-7))).toEqual({});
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

  it("적은 자릿수를 그대로 보인다", () => {
    expect(myPriceText(at(70000), "005930.KS")).toBe("70,000");
    expect(myPriceText(at(70000.5), "005930.KS")).toBe("70,000.5"); // 여러 번 산 평균
    expect(myPriceText(at(400), "AAPL")).toBe("400.00");
    expect(myPriceText(at(1.0891), "EURUSD=X")).toBe("1.0891");
    expect(myPriceText(at(0.000015), "SHIB-USD")).toBe("0.000015");
  });

  it("가장 가까운 가격을 고른다", () => {
    const prices = [at(80000, "목표"), at(60000)];
    expect(cardNote(prices, 75000, "005930.KS")?.text).toBe("목표 80,000까지 +6.7%");
    expect(cardNote(prices, 61000, "005930.KS")?.text).toBe("내 가격 60,000까지 -1.6%");
    expect(cardNote([], 61000, "005930.KS")).toBeUndefined();
  });

  it("적을 때의 종가에서 다가가 닿거나 지나치면 도달이다", () => {
    const up = { ...at(110), from: 100 };
    expect([109.99, 110, 120].map((now) => isReached(up, now))).toEqual([false, true, true]);
    const down = { ...at(90), from: 100 };
    expect([90.01, 90, 80].map((now) => isReached(down, now))).toEqual([false, true, true]);
    expect(isReached(at(110), 120)).toBe(false); // 예전에 적어 방향을 모른다
    expect(isReached({ ...at(100), from: 100 }, 100)).toBe(false); // 적은 날의 종가 그대로
    // float32 오차: 지금 종가를 적은 것은 다가간 것이 아니고, 오차만큼 모자라도 닿은 것이다
    expect(isReached({ ...at(342.43), from: 342.429993 }, 342.43)).toBe(false);
    expect(isReached({ ...at(340.01), from: 340.01001 }, 339)).toBe(false);
    expect(isReached({ ...at(342.43), from: 300 }, 342.429993)).toBe(true);
  });

  it("카드에는 더 멀어도 닿은 가격을 먼저 적는다", () => {
    const prices = [
      { ...at(110, "목표"), from: 100 },
      { ...at(121), from: 100 },
    ];
    expect(cardNote(prices, 120, "AAPL")).toEqual({ text: "목표 110.00 도달", reached: true });
    expect(cardNote(prices, 105, "AAPL")?.reached).toBe(false);
  });

  it("적을 때의 종가를 저장하고, 틀린 값이면 그것만 버린다", () => {
    const items = [{ ...at(3), from: 2 }, { ...at(2), from: "x" }, at(1)];
    expect(parseMyPrices({ A: items }).A).toEqual([{ ...at(3), from: 2 }, at(2), at(1)]);
  });

  it("그림에는 직접 적은 값이라고 적는다", () => {
    expect(myPriceNotes([at(80000, "목표"), at(60000)], "005930.KS")).toEqual([
      "내 가격선(직접 적은 값): 목표 80,000, 내 가격 60,000",
    ]);
    expect(myPriceNotes([], "AAPL")).toEqual([]);
  });
});
