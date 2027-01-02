// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { watchlist } from "@/lib/watchlist";

import { WatchButton } from "./watch-button";

const APPLE = { code: "AAPL", name: "Apple", market: "NMS", kind: "stock" as const };
const items = () => watchlist.current().value;
const button = (name: string) => screen.getByRole<HTMLButtonElement>("button", { name });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  watchlist.update(() => []);
  localStorage.clear();
});

describe("WatchButton", () => {
  it("추가하고 뺀다. 주소의 코드가 소문자여도 같은 종목이다", () => {
    render(<WatchButton code="aapl" symbol={APPLE} />);
    fireEvent.click(button("관심종목 추가"));
    expect(items()).toEqual([{ code: "AAPL", name: "Apple" }]);
    fireEvent.click(button("관심종목 빼기"));
    expect(items()).toEqual([]);
  });

  it("넣으면 하트를 채우고 빼면 비운다", () => {
    render(<WatchButton code="AAPL" symbol={APPLE} />);
    expect(button("관심종목 추가").classList.contains("on")).toBe(false);
    fireEvent.click(button("관심종목 추가"));
    expect(button("관심종목 빼기").classList.contains("on")).toBe(true);
    fireEvent.click(button("관심종목 빼기"));
    expect(button("관심종목 추가").classList.contains("on")).toBe(false);
  });

  it("이 종목의 차트를 받기 전에는 추가할 수 없지만 뺄 수는 있다", () => {
    const { rerender } = render(<WatchButton code="AAPL" />);
    expect(button("관심종목 추가").disabled).toBe(true);
    rerender(<WatchButton code="MSFT" symbol={APPLE} />); // 이전 종목의 응답이 남아 있다
    expect(button("관심종목 추가").disabled).toBe(true);

    watchlist.update(() => [{ code: "GONE", name: "상장폐지" }]);
    rerender(<WatchButton code="GONE" />);
    fireEvent.click(button("관심종목 빼기"));
    expect(items()).toEqual([]);
  });

  it("40개가 차면 알린다", () => {
    watchlist.update(() => Array.from({ length: 40 }, (_, i) => ({ code: `S${i}`, name: "x" })));
    render(<WatchButton code="AAPL" symbol={APPLE} />);
    expect(button("관심종목 추가").disabled).toBe(true);
    expect(screen.getByText(/40개까지입니다/)).toBeTruthy();
  });

  it("코드로 저장된 이름은 차트에서 받은 이름으로 채운다", () => {
    watchlist.update(() => [{ code: "AAPL", name: "AAPL" }]);
    const { rerender } = render(<WatchButton code="AAPL" symbol={{ ...APPLE, name: "AAPL" }} />);
    expect(items()[0]!.name).toBe("AAPL");
    rerender(<WatchButton code="AAPL" symbol={APPLE} />);
    expect(items()[0]!.name).toBe("Apple");
  });

  it("저장하지 못하면 이 탭에서만 유지된다고 알린다", () => {
    render(<WatchButton code="AAPL" symbol={APPLE} />);
    expect(screen.queryByRole("status")).toBeNull();
    const blocked = () => {
      throw new DOMException("가득 참", "QuotaExceededError");
    };
    vi.stubGlobal("localStorage", { getItem: () => null, setItem: blocked });
    fireEvent.click(button("관심종목 추가"));
    expect(button("관심종목 빼기")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toMatch(/이 탭에서만/);
  });
});
