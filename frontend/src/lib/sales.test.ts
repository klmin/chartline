import { describe, expect, it } from "vitest";

import {
  addSale,
  isDay,
  newSale,
  parseSales,
  removeSale,
  type Sale,
  SALES_MAX,
  salesIn,
  saleTotals,
  saleYears,
} from "./sales";

const sale = (id: string, over: Partial<Sale> = {}): Sale => ({
  id,
  code: "AAPL",
  name: "Apple",
  date: "2026-12-29",
  quantity: 2,
  cost: 100,
  price: 150,
  ...over,
});

describe("sales", () => {
  it("형식이 틀린 항목과 같은 id 를 버린다", () => {
    const broken = [
      null,
      sale(""),
      sale("b", { date: "2026-02-30" }),
      sale("c", { date: "2026-1-1" }),
      sale("d", { quantity: 0 }),
      sale("e", { price: NaN }),
      sale("f", { code: "a b" }),
      sale("a", { price: 1 }),
    ];
    expect(parseSales([sale("a"), ...broken])).toEqual([sale("a")]);
    expect(parseSales("x")).toEqual([]);
    expect(["2028-02-29", "2027-02-29", "", null].map(isDay)).toEqual([true, false, false, false]);
  });

  it("같은 값으로 두 번 팔아도 따로 남고, 가득 차면 더하지 않는다", () => {
    const own = { code: "AAPL", name: "Apple", quantity: 10, price: 100 };
    const twice = [1, 2].map(() => newSale(own, 2, 150, "2026-12-29"));
    const list = twice.reduce(addSale, []);
    expect(list).toMatchObject([sale(list[0]!.id), sale(list[1]!.id)]);
    expect(removeSale(list, list[0]!.id)).toEqual([list[1]]);
    const full = Array.from({ length: SALES_MAX }, (_, i) => sale(`${i}`));
    expect(addSale(full, sale("new"))).toEqual(full);
  });

  it("해마다 최근 것부터 보인다", () => {
    const list = [
      sale("a", { date: "2026-01-02" }),
      sale("b", { date: "2025-12-31" }),
      sale("c"),
      sale("d"),
    ];
    expect(saleYears(list)).toEqual(["2026", "2025"]);
    expect(salesIn(list, "2026").map(({ id }) => id)).toEqual(["d", "c", "a"]);
  });

  it("통화마다 합하고 통화를 모르는 종목은 뺀다", () => {
    const list = [
      sale("a"),
      sale("b", { quantity: 1, cost: 200, price: 150 }),
      sale("c", { code: "005930.KS", quantity: 10, cost: 70000, price: 77000 }),
      sale("d", { code: "7203.T" }),
    ];
    expect(saleTotals(list)).toEqual([
      { unit: "달러", code: "AAPL", gain: 50, ratio: 0.125 },
      { unit: "원", code: "005930.KS", gain: 70000, ratio: 0.1 },
    ]);
  });
});
