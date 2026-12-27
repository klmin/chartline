// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { recentSymbols } from "@/lib/recent-symbols";

import { SymbolSearch } from "./symbol-search";

const SAMSUNG = { code: "005930.KS", name: "삼성전자", market: "KOSPI", kind: "stock" };

function renderSearch() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <SymbolSearch debounceMs={200} />
    </QueryClientProvider>,
  );
  return screen.getByRole("combobox", { name: "종목 검색" });
}

async function type(input: HTMLElement, value: string) {
  fireEvent.change(input, { target: { value } });
  await act(() => vi.advanceTimersByTimeAsync(200)); // 디바운스
  // 응답 처리와 TanStack Query 의 알림(setTimeout 0)까지 흘려 보낸다
  for (let i = 0; i < 3; i++) await act(() => vi.advanceTimersByTimeAsync(10));
}

beforeEach(() => vi.useFakeTimers());
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("SymbolSearch", () => {
  it("입력이 멈춘 뒤 한 번만 검색하고 결과를 차트 링크로 보여 준다", async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json([SAMSUNG]));
    vi.stubGlobal("fetch", fetchMock);
    const input = renderSearch();

    fireEvent.change(input, { target: { value: "삼" } });
    fireEvent.change(input, { target: { value: "삼성" } });
    await type(input, " 삼성 ");

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect((fetchMock.mock.calls[0]?.[0] as URL).searchParams.get("q")).toBe("삼성");
    const link = screen.getByRole("option", { name: /삼성전자/ });
    expect(link.getAttribute("href")).toBe("/chart?code=005930.KS");
  });

  it("빈 입력은 요청하지 않는다", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    await type(renderSearch(), "   ");

    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("결과가 없거나 실패하면 알려 준다", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(Response.json([]))
        .mockResolvedValueOnce(new Response("", { status: 503 })),
    );
    const input = renderSearch();

    await type(input, "없는종목");
    expect(screen.getByText(/찾는 종목이 없습니다.*6자리 코드/)).toBeTruthy();

    await type(input, "실패");
    expect(screen.getByRole("alert").textContent).toBe("요청이 실패했습니다(HTTP 503)");
  });

  describe("키보드", () => {
    const PREFERRED = { ...SAMSUNG, code: "005935.KS", name: "삼성전자우" };
    /** 결과를 띄우고, 후보를 누르면 그 주소를 opened 에 적는다 */
    const search = async (value = "삼성") => {
      const opened: (string | null)[] = [];
      vi.stubGlobal(
        "fetch",
        vi.fn().mockImplementation(async () => Response.json([SAMSUNG, PREFERRED])),
      );
      const input = renderSearch();
      await type(input, value);
      document.addEventListener(
        "click",
        (event) => {
          const link = (event.target as Element).closest("a");
          if (link) opened.push(link.getAttribute("href"));
          event.preventDefault();
        },
        { capture: true, signal: clicks.signal },
      );
      return { input, opened };
    };
    let clicks: AbortController;
    beforeEach(() => void (clicks = new AbortController()));
    afterEach(() => clicks.abort());
    const selected = () => screen.queryByRole("option", { selected: true })?.textContent;

    it("방향키로 돌아가며 고르고 엔터로 연다", async () => {
      const { input, opened } = await search();
      expect(selected()).toBeUndefined();

      fireEvent.keyDown(input, { key: "ArrowDown" });
      fireEvent.keyDown(input, { key: "ArrowDown" });
      expect(selected()).toContain("삼성전자우");
      expect(input.getAttribute("aria-activedescendant")).toBe(
        screen.getByRole("option", { selected: true }).id,
      );
      fireEvent.keyDown(input, { key: "ArrowDown" });
      expect(selected()).toContain("005930.KS");
      fireEvent.keyDown(input, { key: "ArrowUp" });
      fireEvent.keyDown(input, { key: "Enter" });
      expect(opened).toEqual(["/chart?code=005935.KS"]);
    });

    it("고르지 않고 엔터를 누르면 첫 후보를 연다", async () => {
      const { input, opened } = await search();
      fireEvent.keyDown(input, { key: "Enter" });
      expect(opened).toEqual(["/chart?code=005930.KS"]);
    });

    it("한글을 조합하는 중의 엔터와, 아직 옛 결과가 보일 때의 엔터는 열지 않는다", async () => {
      const { input, opened } = await search();
      fireEvent.keyDown(input, { key: "Enter", isComposing: true });
      fireEvent.change(input, { target: { value: "애플" } });
      expect(screen.getAllByRole("option")).toHaveLength(2); // 새 결과가 올 때까지 둔다
      fireEvent.keyDown(input, { key: "Enter" });
      expect(opened).toEqual([]);
    });

    it("응답을 기다리는 동안의 엔터와, 고른 후보가 사라진 뒤의 엔터는 다른 종목을 열지 않는다", async () => {
      const { input, opened } = await search();
      let release = () => {};
      const held = new Promise<void>((resolve) => (release = resolve));
      vi.stubGlobal(
        "fetch",
        vi.fn().mockImplementation(async () => {
          await held;
          return Response.json([SAMSUNG]);
        }),
      );
      await type(input, "삼성전"); // 디바운스는 끝났고 응답은 오지 않았다
      fireEvent.keyDown(input, { key: "Enter" });
      expect(opened).toEqual([]);

      fireEvent.keyDown(input, { key: "ArrowUp" });
      expect(selected()).toContain("삼성전자우");
      release();
      for (let i = 0; i < 3; i++) await act(() => vi.advanceTimersByTimeAsync(10));
      expect(screen.getAllByRole("option")).toHaveLength(1);
      fireEvent.keyDown(input, { key: "Enter" });
      expect(opened).toEqual([]);

      fireEvent.keyDown(input, { key: "ArrowDown" });
      fireEvent.keyDown(input, { key: "Enter" });
      expect(opened).toEqual(["/chart?code=005930.KS"]);
    });

    it("글자를 더 치면 고른 것을 풀고, 후보를 누르는 동안 입력 칸의 초점을 둔다", async () => {
      const { input } = await search();
      fireEvent.keyDown(input, { key: "ArrowDown" });
      expect(selected()).toBeTruthy();
      fireEvent.change(input, { target: { value: "삼성전" } });
      expect(selected()).toBeUndefined();
      expect(fireEvent.mouseDown(screen.getAllByRole("option")[0]!)).toBe(false); // preventDefault
    });

    it("Esc 와 바깥으로 나가면 닫고, 방향키로 다시 연다", async () => {
      const { input } = await search();
      fireEvent.keyDown(input, { key: "Escape" });
      expect(screen.queryByRole("listbox")).toBeNull();
      fireEvent.keyDown(input, { key: "ArrowDown" });
      expect(screen.getByRole("listbox", { name: "검색 결과" })).toBeTruthy();
      expect(selected()).toBeUndefined();

      fireEvent.blur(input); // 휴대폰에서 자판을 내렸다
      expect(screen.getByRole("listbox")).toBeTruthy();
      fireEvent.pointerDown(screen.getByRole("listbox"));
      expect(screen.getByRole("listbox")).toBeTruthy();
      fireEvent.pointerDown(document.body);
      expect(screen.queryByRole("listbox")).toBeNull();

      fireEvent.keyDown(input, { key: "ArrowDown" });
      fireEvent.blur(input, { relatedTarget: document.body });
      expect(screen.queryByRole("listbox")).toBeNull();
    });
  });

  describe("최근 본 종목", () => {
    const save = () => recentSymbols.update(() => [{ code: "AAPL", name: "애플" }]);

    it("빈 칸을 누르면 보이고, 처음 화면에서는 가리지 않게 닫아 둔다", () => {
      save();
      const input = renderSearch();
      expect(screen.queryByRole("listbox")).toBeNull();

      fireEvent.click(input);
      const link = screen.getByRole("option", { name: /애플/ });
      expect(link.getAttribute("href")).toBe("/chart?code=AAPL");

      fireEvent.click(screen.getByRole("button", { name: "모두 지우기" }));
      expect(screen.queryByRole("listbox")).toBeNull();
      expect(recentSymbols.current().value).toEqual([]);
      expect(document.activeElement).toBe(input); // 단추가 사라져도 초점을 잃지 않는다
    });

    it("고르지 않고 엔터를 눌러도 열지 않는다", () => {
      save();
      const input = renderSearch();
      fireEvent.click(input);
      const click = vi.spyOn(HTMLElement.prototype, "click");
      fireEvent.keyDown(input, { key: "Enter" });
      expect(click).not.toHaveBeenCalled();
      click.mockRestore();
    });
  });
});
