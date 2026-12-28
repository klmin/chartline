import { describe, expect, it } from "vitest";

import {
  type Holding,
  HOLDINGS_MAX,
  moneyText,
  parseHoldings,
  profit,
  removeHolding,
  setHolding,
  totals,
} from "./holdings";

const own = (code: string, quantity = 10, price = 100): Holding => ({
  code,
  name: code,
  quantity,
  price,
});

describe("저장", () => {
  it("형식이 틀리거나 0 이하인 항목과 중복을 버린다", () => {
    const stored = [
      own("aapl"),
      own("AAPL", 1),
      own("A", 0),
      own("B", 1, -1),
      { ...own("C"), quantity: "3" },
      { ...own("D"), price: null },
      own("a b"),
      null,
    ];
    expect(parseHoldings(stored)).toEqual([{ ...own("AAPL"), name: "aapl" }]);
    expect(parseHoldings("x")).toEqual([]);
    expect(parseHoldings([own("BTC-USD", 0.12345678)])[0]?.quantity).toBe(0.123457);
  });

  it("있던 종목은 자리를 지키고 바뀌며, 가득 차면 더하지 않는다", () => {
    const list = [own("A"), own("B")];
    expect(setHolding(list, own("A", 5, 90))).toEqual([own("A", 5, 90), own("B")]);
    expect(setHolding(list, own("C")).map(({ code }) => code)).toEqual(["A", "B", "C"]);
    expect(removeHolding(list, "A")).toEqual([own("B")]);
    const full = Array.from({ length: HOLDINGS_MAX }, (_, i) => own(`S${i}`));
    expect(setHolding(full, own("NEW"))).toEqual(full);
    expect(setHolding(full, own("S3", 7))[3]?.quantity).toBe(7);
  });
});

describe("손익", () => {
  it("산 금액과 견준다", () => {
    expect(profit(own("A", 10, 100), 120)).toEqual({
      value: 1200,
      gain: 200,
      ratio: expect.closeTo(0.2),
    });
    expect(profit(own("A", 10, 100), 75).gain).toBe(-250);
  });

  it("통화마다 합하고, 시세를 모르는 종목이 있거나 통화를 모르면 합하지 않는다", () => {
    const list = [own("005930.KS", 10, 100), own("AAPL"), own("035720.KQ", 1, 1000), own("7203.T")];
    const prices = new Map([
      ["005930.KS", 150],
      ["035720.KQ", 900],
      ["7203.T", 1],
    ]);
    expect(totals(list, prices)).toEqual([
      { unit: "원", code: "005930.KS", value: 2400, gain: 400, ratio: 0.2 },
    ]);
    expect(totals(list, prices.set("AAPL", 90)).map(({ unit }) => unit)).toEqual(["원", "달러"]);
  });

  it("통화를 붙인다", () => {
    expect(moneyText("005930.KS", 1234567.6)).toBe("1,234,568원");
    expect(moneyText("BRK-B", -12.5, true)).toBe("-12.50달러");
    expect(moneyText("BTC-USD", 3, true)).toBe("+3.00달러");
    expect(moneyText("BTC-KRW", 3)).toBe("3원");
    for (const code of ["7203.T", "BTC-EUR", "600519.SS"]) expect(moneyText(code, 3)).toBe("3.00");
  });
});
