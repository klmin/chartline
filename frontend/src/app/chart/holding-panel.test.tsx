// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { holdings } from "@/lib/holdings";
import { sales } from "@/lib/sales";

import { Sales } from "../sales";
import { HoldingPanel } from "./holding-panel";

const fill = (label: string, value: string) =>
  fireEvent.change(screen.getByRole("spinbutton", { name: label }), { target: { value } });

afterEach(() => {
  cleanup();
  localStorage.clear();
});

describe("HoldingPanel", () => {
  it("고치기 전 가격은 반올림하지 않아 그대로 되돌릴 수 있다", () => {
    const own = { code: "005930.KS", name: "삼성전자", quantity: 3, price: 70333.333333333 };
    holdings.update(() => [own]);
    render(<HoldingPanel code={own.code} name={own.name} close={71000} />);
    fill("사고판 수량", "1");
    fill("사고판 가격", "71000");
    fireEvent.click(screen.getByText("샀어요"));
    expect(screen.getByRole("status").textContent).toContain("산 평균 가격 70,333.333333333원");
  });

  it("다른 탭에서 막 바꾼 보유에 반영하고, 그 사이 팔 수 없게 됐으면 그대로 둔다", () => {
    const own = { code: "AAPL", name: "Apple", quantity: 10, price: 100 };
    const otherTab = (quantity: number) =>
      localStorage.setItem("chartline.holdings", JSON.stringify([{ ...own, quantity }]));
    holdings.update(() => [own]);
    render(<HoldingPanel code="AAPL" name="Apple" close={120} />);
    fill("사고판 수량", "2");
    fill("사고판 가격", "100");
    otherTab(15); // storage 이벤트가 아직 오지 않았다
    fireEvent.click(screen.getByText("샀어요"));
    expect(holdings.current().value[0]!.quantity).toBe(17);
    expect(screen.getByRole("status").textContent).toContain("고치기 전: 15주");

    fill("사고판 수량", "5");
    fill("사고판 가격", "100");
    otherTab(3);
    fireEvent.click(screen.getByText("팔았어요"));
    expect(holdings.current().value[0]!.quantity).toBe(3);
    expect(sales.current().value).toEqual([]);
    expect(screen.getByRole("status").textContent).toMatch(/^다른 창에서 보유가 바뀌어/);
  });

  it("다 팔았는데 판 기록만 저장하지 못하면 남겼다고 하지 않고 알린다", () => {
    holdings.update(() => [{ code: "AAPL", name: "Apple", quantity: 10, price: 100 }]);
    render(<HoldingPanel code="AAPL" name="Apple" close={120} />);
    fill("사고판 수량", "10");
    fill("사고판 가격", "120");
    const save = Storage.prototype.setItem;
    const full = vi.spyOn(Storage.prototype, "setItem").mockImplementation(function (
      this: Storage,
      key,
      text,
    ) {
      if (key === "chartline.sales") throw new DOMException("full", "QuotaExceededError");
      save.call(this, key, text);
    });
    fireEvent.click(screen.getByText("팔았어요"));
    expect(holdings.current()).toEqual({ value: [], saved: true });
    expect(screen.getByRole("status").textContent).toMatch(/^판 것을 뺐습니다. 고치기 전/);
    expect(screen.getByRole("alert").textContent).toMatch(/^판 기록을 저장하지 못했습니다/);
    cleanup();
    render(<Sales />);
    expect(screen.getByRole("alert").textContent).toMatch(/^판 기록을 저장하지 못했습니다/);
    full.mockRestore();
    act(() => sales.update(() => [])); // 저장하지 못한 변경을 비운다
    expect(sales.current()).toEqual({ value: [], saved: true });
  });

  it("더 산 것과 판 것을 반영하고, 고치기 전 값을 알린다", () => {
    holdings.update(() => [{ code: "AAPL", name: "Apple", quantity: 10, price: 100 }]);
    render(<HoldingPanel code="AAPL" name="Apple" close={120} />);
    fireEvent.click(screen.getByText("더 사거나 판 것 반영하기"));
    const button = (name: string) => screen.getByRole<HTMLButtonElement>("button", { name });
    expect([button("샀어요").disabled, button("팔았어요").disabled]).toEqual([true, true]);

    fill("사고판 수량", "5");
    fill("사고판 가격", "70");
    expect(screen.getByText("사면 15주, 산 평균 가격 90.00달러")).toBeTruthy();
    expect(screen.getByText(/^팔면 손익/).textContent).toBe(
      "팔면 손익 -150.00달러 (-30.0%), 남는 것 5주, 산 평균 가격 100.00달러",
    );
    fireEvent.click(button("샀어요"));
    expect(holdings.current().value[0]).toMatchObject({ quantity: 15, price: 90 });
    expect(screen.getByRole("status").textContent).toBe(
      "산 것을 더했습니다. 고치기 전: 10주, 산 평균 가격 100달러",
    );
    expect(screen.getByRole<HTMLInputElement>("spinbutton", { name: "수량" }).value).toBe("15");
    expect(document.activeElement?.textContent).toBe("보유");

    fill("사고판 수량", "16");
    fill("사고판 가격", "120");
    expect(button("팔았어요").disabled).toBe(true);
    expect(screen.getByText("가진 것보다 많이 팔 수는 없습니다.")).toBeTruthy();
    fill("사고판 수량", "15");
    fireEvent.change(screen.getByLabelText("판 날"), { target: { value: "2999-01-01" } });
    expect(button("팔았어요").disabled).toBe(true);
    expect(screen.getByText("판 날은 오늘까지의 날짜로 적으세요.")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("판 날"), { target: { value: "2025-12-30" } });
    expect(sales.current().value).toEqual([]); // 산 것은 남기지 않는다
    fireEvent.click(button("팔았어요"));
    expect(holdings.current().value).toEqual([]);
    expect(sales.current().value).toMatchObject([
      { code: "AAPL", name: "Apple", date: "2025-12-30", quantity: 15, cost: 90, price: 120 },
    ]);
    expect(screen.getByRole("status").textContent).toMatch(
      /^판 것을 빼고 첫 화면의 판 기록에 남겼습니다.*고치기 전: 15주/,
    );
  });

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
