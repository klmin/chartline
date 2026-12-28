// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { holdings } from "@/lib/holdings";

import { HoldingPanel } from "./holding-panel";

const fill = (label: string, value: string) =>
  fireEvent.change(screen.getByRole("spinbutton", { name: label }), { target: { value } });

afterEach(() => {
  cleanup();
  localStorage.clear();
});

describe("HoldingPanel", () => {
  it("적고, 고치고, 지운다", () => {
    render(<HoldingPanel code="AAPL" name="Apple" close={120} />);
    fill("수량", "2.5");
    fill("산 평균 가격", "100");
    const save = screen.getByRole("button", { name: "저장" });
    save.focus();
    fireEvent.click(save);
    expect(document.activeElement).toBe(save); // 자판의 초점을 잃지 않는다
    expect(screen.getByRole("status").textContent).toBe("적었습니다.");
    expect(holdings.current().value).toEqual([
      { code: "AAPL", name: "Apple", quantity: 2.5, price: 100 },
    ]);
    expect(screen.getByText(/마지막 종가로/).textContent).toBe(
      "마지막 종가로 300.00달러, +50.00달러 (+20.0%)",
    );

    fill("수량", "1");
    fireEvent.click(screen.getByRole("button", { name: "고치기" }));
    expect(holdings.current().value[0]?.quantity).toBe(1);

    fireEvent.click(screen.getByRole("button", { name: "지우기" }));
    expect(holdings.current().value).toEqual([]);
    expect(document.activeElement?.textContent).toBe("보유");
    expect(screen.getByRole<HTMLInputElement>("spinbutton", { name: "수량" }).value).toBe("");
  });
});
