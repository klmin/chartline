import { describe, expect, it } from "vitest";

import {
  type Holding,
  dayChange,
  HOLDINGS_MAX,
  moneyText,
  parseHoldings,
  type Quote,
  profit,
  removeHolding,
  setHolding,
  totals,
  unitPriceText,
  buyMore,
  exactPriceText,
  sellSome,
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
    const coin = own("SHIB-USD", 0.12345678, 0.0000125); // 자릿수를 깎지 않는다
    expect(parseHoldings([coin])).toEqual([coin]);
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
    const prices = new Map<string, Quote>([
      ["005930.KS", { price: 150, change: 30 }],
      ["035720.KQ", { price: 900, change: -100 }],
      ["7203.T", { price: 1, change: 0 }],
    ]);
    expect(totals(list, prices)).toEqual([
      {
        unit: "원",
        code: "005930.KS",
        value: 2400,
        gain: 400,
        ratio: 0.2,
        day: { gain: 200, ratio: 200 / 2200 },
      },
    ]);
    expect(
      totals(list, prices.set("AAPL", { price: 90, change: null })).map(({ unit }) => unit),
    ).toEqual(["원", "달러"]);
  });

  it("전 거래일보다 얼마나 늘었는지 낸다. 등락을 모르면 비운다", () => {
    const change = dayChange(own("A", 10), { price: 110, change: 10 });
    expect(change).toEqual({ gain: 100, ratio: 0.1 });
    expect(dayChange(own("A"), { price: 110, change: null })).toBeNull();
  });

  it("통화를 붙인다", () => {
    expect(moneyText("005930.KS", 1234567.6)).toBe("1,234,568원");
    expect(moneyText("BRK-B", -12.5, true)).toBe("-12.50달러");
    expect(moneyText("BTC-USD", 3, true)).toBe("+3.00달러");
    expect(moneyText("BTC-KRW", 3)).toBe("3원");
    expect(moneyText("AAM-WTA", 3)).toBe("3.00달러");
    for (const code of ["7203.T", "BTC-EUR", "600519.SS", "KRW=X", "^KS11", "CL=F"])
      expect(moneyText(code, 3)).toBe("3.00");
  });

  it("한 주의 가격은 싸도 0 으로 보이지 않는다", () => {
    expect(unitPriceText("005930.KS", 71200.4)).toBe("71,200원");
    expect(unitPriceText("DOGE-KRW", 0.4)).toBe("0.4원");
    expect(unitPriceText("AAPL", 343.4)).toBe("343.40달러");
    expect(unitPriceText("SHIB-USD", 0.0000125)).toBe("0.0000125달러");
  });
});

describe("exactPriceText", () => {
  it("저장된 값을 그대로 적는다", () => {
    expect(exactPriceText("005930.KS", 100.4)).toBe("100.4원");
    expect(exactPriceText("AAPL", 1.0049)).toBe("1.0049달러");
    expect(exactPriceText("SHIB-USD", 0.000012345678)).toBe("0.000012345678달러");
  });
});

describe("buyMore, sellSome", () => {
  const own = { code: "AAPL", name: "Apple", quantity: 10, price: 100 };

  it("더 사면 산 평균 가격은 쓴 금액 ÷ 수량이다", () => {
    expect(buyMore(own, 5, 70)).toEqual({ ...own, quantity: 15, price: 90 });
    const cheap = { ...own, quantity: 1e9, price: 0.00001 };
    expect(buyMore(cheap, 1e9, 0.00003).price).toBe(0.00002);
  });

  it("팔면 산 평균 가격은 그대로다. 다 팔면 null, 넘치면 undefined", () => {
    expect(sellSome(own, 4)).toEqual({ ...own, quantity: 6 });
    expect(sellSome(own, 10)).toBeNull();
    expect(sellSome(own, 10.5)).toBeUndefined();
    expect(sellSome({ ...own, quantity: 0.3 }, 0.1)?.quantity).toBe(0.2);
    expect(sellSome({ ...own, quantity: 0.1 + 0.2 }, 0.3)).toBeNull();
  });
});
