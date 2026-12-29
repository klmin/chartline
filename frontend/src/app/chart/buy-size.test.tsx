// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { PriceLine } from "@/lib/price-lines";

import { BuySize } from "./buy-size";

const step = (n: number, price: number, quantity_per_loss: number | null) =>
  ({ kind: "buy", price, quantity_per_loss, buy: { step: n }, formula: {} }) as PriceLine;
const LINES = [step(1, 61000, 1 / 6000), step(2, 59000, 1 / 5800)];

const input = () => screen.getByRole<HTMLInputElement>("spinbutton");
const type = (value: string) => fireEvent.change(input(), { target: { value } });
const rows = () =>
  screen
    .queryAllByRole("row")
    .slice(1)
    .map((r) => [...r.children].map((c) => c.textContent));

afterEach(() => {
  cleanup();
  localStorage.clear();
});

describe("BuySize", () => {
  it("적은 금액으로 수량과 금액을 보이고, 비우면 지운다", () => {
    render(<BuySize code="005930.KS" lines={LINES} />);
    expect(rows()).toEqual([]);
    type("100000");
    expect(rows()).toEqual([
      ["1차 매수", "16주", "976,000원"],
      ["2차 매수", "17주", "1,003,000원"],
      ["합계", "33주", "1,979,000원"],
    ]);
    expect(screen.getByText(/손실이 100,000원 이내/)).toBeTruthy();
    type("5000");
    expect(screen.getByText("한 주도 살 수 없는 금액입니다.")).toBeTruthy();
    expect(screen.queryByText(/손실이|적으면/)).toBeNull();
    type("");
    expect(input().value).toBe("");
    expect(screen.queryByText(/한 주도/)).toBeNull();
  });

  it("통화마다 따로 기억한다", () => {
    render(<BuySize code="005930.KS" lines={LINES} />);
    type("100000");
    cleanup();
    render(<BuySize code="AAPL" lines={LINES} />);
    expect(input().value).toBe("");
    cleanup();
    render(<BuySize code="000660.KS" lines={LINES} />);
    expect(input().value).toBe("100000");
  });

  it("손절선이 없거나 통화를 모르면 그리지 않는다", () => {
    render(<BuySize code="005930.KS" lines={[step(1, 100, null)]} />);
    render(<BuySize code="7203.T" lines={LINES} />);
    expect(screen.queryByRole("spinbutton")).toBeNull();
  });
});
