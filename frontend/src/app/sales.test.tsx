// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { type Sale, sales } from "@/lib/sales";

import { Sales } from "./sales";

const sale = (id: string, date: string, over: Partial<Sale> = {}): Sale => ({
  id,
  code: "AAPL",
  name: "Apple",
  date,
  quantity: 2,
  cost: 100,
  price: 150,
  ...over,
});
const show = (...items: Sale[]) => {
  sales.update(() => items);
  render(<Sales />);
};
const rows = () => screen.getAllByRole("row").slice(1);

afterEach(() => {
  cleanup();
  localStorage.clear();
});

describe("Sales", () => {
  it("없으면 그리지 않는다", () => {
    show();
    expect(screen.queryByRole("region")).toBeNull();
  });

  it("최근 해부터 손익과 합계를 보이고 해를 고른다", () => {
    show(
      sale("a", "2025-03-04", { price: 90 }),
      sale("b", "2026-01-02"),
      sale("c", "2026-05-06", { price: 200 }),
    );
    expect(rows().map((row) => row.textContent)).toEqual([
      expect.stringContaining("+200.00달러 (+100.0%)2026-05-062100.00달러200.00달러"),
      expect.stringContaining("2026-01-02"),
      "달러 합계+300.00달러 (+75.0%)",
    ]);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "2025" } });
    expect(rows()).toHaveLength(2);
    expect(rows()[1]!.textContent).toBe("달러 합계-20.00달러 (-10.0%)");
  });

  it("마지막 기록을 지워도 되돌릴 수 있다", () => {
    show(sale("a", "2026-01-02"));
    fireEvent.click(screen.getByRole("button", { name: "2026-01-02 Apple 판 기록 지우기" }));
    expect(sales.current().value).toEqual([]);
    expect(screen.queryByRole("table")).toBeNull();
    fireEvent.click(within(screen.getByRole("status")).getByRole("button", { name: "되돌리기" }));
    expect(sales.current().value).toEqual([sale("a", "2026-01-02")]);
    expect(screen.queryByRole("status")).toBeNull();
    expect(rows()).toHaveLength(2);
  });

  it("열 개를 먼저 보이고, 합계는 모두 더한다", () => {
    show(...Array.from({ length: 12 }, (_, i) => sale(`${i}`, "2026-01-02")));
    expect(rows()).toHaveLength(11);
    expect(rows().at(-1)!.textContent).toContain("+1,200.00달러");
    fireEvent.click(screen.getByRole("button", { name: "2개 더 보기" }));
    expect(rows()).toHaveLength(13);
  });
});
