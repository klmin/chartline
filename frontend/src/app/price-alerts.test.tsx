// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { myPrices } from "@/lib/my-prices";
import { alertsOn } from "@/lib/price-alerts";

import { AlertSwitch } from "./chart/alert-switch";
import { PriceAlerts } from "./price-alerts";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

let price = 340;
const respond = async (url: URL) =>
  Response.json({
    source: "x",
    items: url.searchParams
      .get("codes")!
      .split(",")
      .map((code) => ({
        code,
        unit: "price",
        quote: { price, change: 0, change_rate: 0, at: "" },
      })),
  });

function show() {
  const fetchMock = vi.fn().mockImplementation(respond);
  vi.stubGlobal("fetch", fetchMock);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <PriceAlerts />
      <AlertSwitch />
    </QueryClientProvider>,
  );
  return fetchMock;
}
const settle = async (ms = 0) => {
  await act(() => vi.advanceTimersByTimeAsync(ms));
  for (let i = 0; i < 3; i++) await act(() => vi.advanceTimersByTimeAsync(10));
};
const links = () => screen.queryAllByRole("link").map((a) => a.textContent);

beforeEach(() => {
  vi.useFakeTimers();
  price = 340;
  myPrices.update(() => ({ AAPL: [{ price: 350, memo: "목표", from: 300 }] }));
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  localStorage.clear();
});

describe("PriceAlerts", () => {
  it("켜야만 시세를 받는다", async () => {
    const fetchMock = show();
    await settle(60_000);
    expect(fetchMock).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "닿으면 알리기" }));
    await settle();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(links()).toEqual([]);
  });

  it("창이 가려져 있어도 받아서 알리고, 닫을 때까지 남기며 다시 알리지 않는다", async () => {
    alertsOn.update(() => true);
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
    const fetchMock = show();
    await settle();
    price = 351;
    await settle(60_000);
    expect(links()).toEqual(["AAPL 목표 350.00 도달"]);
    expect(screen.getByRole("link").getAttribute("href")).toBe("/chart?code=AAPL");
    const calls = fetchMock.mock.calls.length;
    await settle(120_000);
    expect(fetchMock).toHaveBeenCalledTimes(calls); // 더 지켜볼 가격이 없다

    fireEvent.click(screen.getByRole("button", { name: "AAPL 목표 350.00 도달 알림 닫기" }));
    expect(links()).toEqual([]);
    cleanup();
    show();
    await settle(60_000);
    expect(links()).toEqual([]);
  });
});

describe("AlertSwitch", () => {
  it("켤 때 알림을 허락받고, 거절하면 화면에만 알린다고 적는다", async () => {
    const requestPermission = vi.fn().mockResolvedValue("denied");
    vi.stubGlobal("Notification", { permission: "default", requestPermission });
    show();
    fireEvent.click(screen.getByRole("button", { name: "닿으면 알리기" }));
    await settle();
    expect(requestPermission).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/윈도우 알림은 뜨지 않습니다/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "닿으면 알리기" })); // 끈다
    await settle();
    expect(requestPermission).toHaveBeenCalledTimes(1);
  });

  it("다 지켜보지 못하면 몇 종목인지 적는다", () => {
    const item = [{ price: 1, memo: "", from: 2 }];
    myPrices.update(() =>
      Object.fromEntries(Array.from({ length: 42 }, (_, i) => [`A${i}`, item])),
    );
    alertsOn.update(() => true);
    show();
    expect(screen.getByText(/2종목은 보지 못합니다/)).toBeTruthy();
  });
});
