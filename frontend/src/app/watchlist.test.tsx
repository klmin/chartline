// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { timeText } from "@/lib/market-overview";
import { backupState } from "@/lib/backup-reminder";
import { myPrices } from "@/lib/my-prices";

import { saveFile } from "@/lib/download";

import { Watchlist } from "./watchlist";

vi.mock("@/lib/download", () => ({ saveFile: vi.fn() }));
vi.mock("@/lib/hooks/use-trends", () => ({ useTrends: () => undefined }));

const KEY = "chartline.watchlist";
const AT = "2026-12-23T11:05:40Z";
const quote = (price: number, change_rate: number | null, change: number | null = null) => ({
  price,
  change,
  change_rate,
  at: AT,
});
const QUOTES: Record<string, { unit: string; quote: ReturnType<typeof quote> | null }> = {
  "005930.KS": { unit: "price", quote: quote(183700, 0.01604) },
  AAPL: { unit: "price", quote: quote(342.43, -0.0026) },
  "^TNX": { unit: "percent", quote: quote(5.011, -0.01, -0.052) },
  NOPE: { unit: "price", quote: null },
};
const store = (...items: [string, string][]) =>
  localStorage.setItem(KEY, JSON.stringify(items.map(([code, name]) => ({ code, name }))));

const respond = async (url: URL) =>
  Response.json({
    source: "yahoo-quote",
    items: url.searchParams
      .get("codes")!
      .split(",")
      .map((code) => ({ code, ...QUOTES[code] })),
  });

function renderList(fetchMock = vi.fn().mockImplementation(respond)) {
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <Watchlist />
    </QueryClientProvider>,
  );
  return fetchMock;
}
const settle = async (ms = 0) => {
  await act(() => vi.advanceTimersByTimeAsync(ms));
  for (let i = 0; i < 3; i++) await act(() => vi.advanceTimersByTimeAsync(10));
};
const cards = () =>
  screen
    .getAllByRole("link")
    .map((a) => [...a.children].map((c) => (c.querySelector(".symbol-name b") ?? c).textContent));
const codes = (fetchMock: ReturnType<typeof vi.fn>) =>
  fetchMock.mock.calls.map(([url]) => (url as URL).searchParams.get("codes"));

beforeEach(() => vi.useFakeTimers());
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("Watchlist", () => {
  it("상태 표로 바꾸면 카드와 줄 세우기를 감추고, 고른 것을 기억한다", async () => {
    store(["005930.KS", "삼성전자"], ["AAPL", "Apple"]);
    renderList();
    await settle();
    fireEvent.click(screen.getByRole("button", { name: "상태 표" }));
    await settle();

    expect(screen.getByRole("table", { name: "관심종목 상태" })).toBeTruthy();
    expect(screen.queryByRole("combobox", { name: "보이는 순서" })).toBeNull();
    expect(localStorage.getItem("chartline.watch-view")).toBe('"table"');

    fireEvent.click(screen.getByRole("button", { name: "미국" }));
    expect(screen.getAllByRole("link")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "상태 표" }));
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("추가한 순서로 현재값·등락을 보여 주고 차트로 연결한다", async () => {
    store(["005930.KS", "삼성전자"], ["AAPL", "Apple"], ["^TNX", "미 국채 10년"], ["NOPE", "없음"]);
    const fetchMock = renderList();
    expect(cards()[0]).toEqual(["삼성전자", "–", "–"]); // 받기 전에도 목록은 보인다
    await settle();

    expect((fetchMock.mock.calls[0]?.[0] as URL).pathname).toBe("/api/market/quotes");
    expect(cards()).toEqual([
      ["삼성전자", "183,700", "+1.60%", timeText(AT)],
      ["Apple", "342.43", "-0.26%", timeText(AT)],
      ["미 국채 10년", "5.011%", "-5.2bp", timeText(AT)],
      ["없음", "–", "–"],
    ]);
    expect(screen.getAllByRole("link")[2]!.getAttribute("href")).toBe("/chart?code=%5ETNX");
    expect(screen.getByText(/이 브라우저나 앱에만 저장되고/)).toBeTruthy();
  });

  it.each([
    ["pre", "정규장 종가", "프리마켓"],
    ["post", "정규장 종가", "애프터마켓"],
    ["regular", "정규장", null],
    ["closed", "장 마감", null],
  ])("%s: 현재값과 시간외 가격을 나눠 보인다", async (session, label, extra) => {
    store(["NVDA", "엔비디아"]);
    myPrices.update(() => ({ NVDA: [{ price: 90, memo: "" }] }));
    const extended = extra && { price: 90, change_rate: -0.1, at: "2026-12-23T12:00:00Z" };
    const nvidia = { ...quote(100, 0.01), session, extended };
    renderList(
      vi.fn(async () =>
        Response.json({ source: "x", items: [{ code: "NVDA", unit: "price", quote: nvidia }] }),
      ),
    );
    await settle();

    const [, price, change, time, ...rest] = cards()[0]!;
    expect([price, change, time]).toEqual(["100.00", "+1.00%", `${label} · ${timeText(AT)}`]);
    if (extra) {
      expect(rest.shift()).toBe(`${extra} 90.00 -10.00% ${timeText("2026-12-23T12:00:00Z")}`);
    }
    // 시간외 가격이 닿아도 내 가격까지의 거리는 정규장 값으로 잰다
    expect(rest).toHaveLength(1);
    expect(rest[0]).toContain("10.0");
  });

  it("직접 적은 가격 중 가장 가까운 것까지 얼마나 남았는지 적는다", async () => {
    store(["005930.KS", "삼성전자"], ["AAPL", "Apple"]);
    const prices = [
      { price: 300000, memo: "" },
      { price: 200000, memo: "목표" },
    ];
    const reached = [{ price: 340, memo: "목표", from: 300 }];
    localStorage.setItem(
      "chartline.my-prices",
      JSON.stringify({ "005930.KS": prices, AAPL: reached }),
    );
    renderList();
    await settle();
    expect(cards()[0]).toContain("목표 200,000까지 +8.9%");
    expect(cards()[1]).toContain("목표 340.00 도달"); // 지금 342.43
  });

  it("메모가 있으면 첫 줄만 보인다", async () => {
    store(["005930.KS", "삼성전자"], ["AAPL", "Apple"]);
    localStorage.setItem("chartline.notes", JSON.stringify({ AAPL: "실적 보고 판다\n둘째 줄" }));
    renderList();
    await settle();
    expect(cards()[0]).toEqual(["삼성전자", "183,700", "+1.60%", timeText(AT)]);
    expect(cards()[1]).toEqual(["Apple", "342.43", "-0.26%", timeText(AT), "실적 보고 판다"]);
  });

  it("순서를 바꿔도 시세를 다시 받지 않는다", async () => {
    store(["005930.KS", "삼성전자"], ["AAPL", "Apple"]);
    const fetchMock = renderList();
    await settle();
    const names = () => cards().map(([name]) => name);
    fireEvent.click(screen.getByRole("button", { name: "순서 바꾸기" }));
    const forward = screen.getByRole("button", { name: "Apple 앞으로" });
    expect(forward.getAttribute("aria-disabled")).toBe("false");
    fireEvent.click(forward);
    expect(names()).toEqual(["Apple", "삼성전자"]);
    fireEvent.click(forward); // 맨 앞에서는 그대로다
    expect(names()).toEqual(["Apple", "삼성전자"]);
    expect(forward.getAttribute("aria-disabled")).toBe("true");
    await settle();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "순서 바꾸기" }));
    expect(screen.queryByRole("button", { name: "Apple 뒤로" })).toBeNull();
  });

  it("등락순으로 볼 수 있고, 저장한 내 순서는 그대로 둔다", async () => {
    store(["NOPE", "없음"], ["AAPL", "Apple"], ["005930.KS", "삼성전자"]);
    const fetchMock = renderList();
    await settle();
    const names = () => cards().map(([name]) => name);
    const order = screen.getByRole("combobox", { name: "보이는 순서" });
    fireEvent.change(order, { target: { value: "up" } });
    expect(names()).toEqual(["삼성전자", "Apple", "없음"]);
    expect(screen.queryByRole("button", { name: "순서 바꾸기" })).toBeNull();
    fireEvent.change(order, { target: { value: "down" } });
    expect(names()).toEqual(["Apple", "삼성전자", "없음"]);
    expect(localStorage.getItem("chartline.watch-order")).toBe('"down"');
    fireEvent.change(order, { target: { value: "mine" } });
    expect(names()).toEqual(["없음", "Apple", "삼성전자"]);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("묶음을 골라 나눠 보고, 고른 묶음이 비면 모두 보인다", async () => {
    store(["005930.KS", "삼성전자"], ["AAPL", "Apple"], ["^TNX", "미 국채 10년"]);
    const fetchMock = renderList();
    await settle();
    const names = () => cards().map(([name]) => name);
    const buttons = within(screen.getByRole("group", { name: "묶음" })).getAllByRole("button");
    expect(buttons.map((b) => b.textContent)).toEqual(["전체", "국내", "미국", "그 밖"]);
    fireEvent.click(screen.getByRole("button", { name: "미국" }));
    expect(names()).toEqual(["Apple"]);
    expect(screen.queryByRole("button", { name: "순서 바꾸기" })).toBeNull();
    await settle();
    expect(fetchMock).toHaveBeenCalledTimes(1); // 나눠 볼 뿐 시세는 모두 받아 둔 것이다

    fireEvent.click(screen.getByRole("button", { name: "Apple 빼기" }));
    expect(names()).toEqual(["삼성전자", "미 국채 10년"]);
    const all = screen.getByRole("button", { name: "전체" });
    expect(all.getAttribute("aria-pressed")).toBe("true");
  });

  it("한 묶음뿐이면 나누는 단추를 두지 않는다", () => {
    store(["AAPL", "Apple"], ["MSFT", "Microsoft"]);
    renderList();
    expect(screen.queryByRole("group", { name: "묶음" })).toBeNull();
  });

  it("내보낸 파일을 다른 브라우저에서 가져오면 있던 것에 더한다", async () => {
    store(["AAPL", "Apple"]);
    localStorage.setItem("chartline.my-prices", '{"AAPL":[{"price":300,"memo":"목표"}]}');
    const owned = [{ code: "AAPL", name: "Apple", quantity: 3, price: 200 }];
    localStorage.setItem("chartline.holdings", JSON.stringify(owned));
    localStorage.setItem("chartline.notes", '{"AAPL":"산 이유"}');
    renderList();
    fireEvent.click(screen.getByRole("button", { name: "내보내기" }));
    const [file, name] = vi.mocked(saveFile).mock.calls[0]!;
    expect(name).toMatch(/^chartline-\d{4}-\d{2}-\d{2}\.json$/);
    cleanup();

    localStorage.clear();
    store(["005930.KS", "삼성전자"]);
    renderList();
    const pick = async (content: Blob) => {
      const files = [new File([content], "backup.json")];
      fireEvent.change(screen.getByLabelText("백업 파일"), { target: { files } });
      await vi.waitFor(() => expect(screen.getByRole("status")).toBeTruthy());
    };
    await pick(file);
    expect(screen.getByRole("status").textContent).toBe(
      "관심종목 1개, 내 가격 1개, 보유 종목 1개, 메모 1개, 판 기록 0개를 더했습니다.",
    );
    expect(cards().map(([title]) => title)).toEqual(["삼성전자", "Apple"]);
    expect(localStorage.getItem("chartline.my-prices")).toContain("300");
    expect(JSON.parse(localStorage.getItem("chartline.holdings")!)).toEqual(owned);
    expect(localStorage.getItem("chartline.notes")).toBe('{"AAPL":"산 이유"}');
  });

  it("내보낸 날을 저장하지 못해도 알린다", () => {
    renderList();
    const full = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("가득 참", "QuotaExceededError");
    });
    fireEvent.click(screen.getByRole("button", { name: "내보내기" }));
    expect(screen.getByText(/이 탭에서만 유지됩니다/)).toBeTruthy();
    full.mockRestore();
    act(() => backupState.update(() => null)); // 저장하지 못한 변경을 다음 테스트로 넘기지 않는다
  });

  it("가져온 가격만 저장하지 못해도 알린다", async () => {
    renderList();
    const setItem = Storage.prototype.setItem;
    const full = vi.spyOn(Storage.prototype, "setItem").mockImplementation(function (
      this: Storage,
      key,
      value,
    ) {
      if (key === "chartline.my-prices") throw new DOMException("가득 참", "QuotaExceededError");
      setItem.call(this, key, value);
    });
    const backup = {
      app: "chartline",
      version: 1,
      watchlist: [{ code: "AAPL", name: "Apple" }],
      my_prices: { AAPL: [{ price: 300, memo: "" }] },
    };
    const files = [new File([JSON.stringify(backup)], "backup.json")];
    fireEvent.change(screen.getByLabelText("백업 파일"), { target: { files } });
    await vi.waitFor(() => expect(screen.getByText(/이 탭에서만 유지됩니다/)).toBeTruthy());
    expect(localStorage.getItem(KEY)).toContain("AAPL");

    full.mockRestore();
    act(() => myPrices.update(() => ({}))); // 저장하지 못한 변경을 다음 테스트로 넘기지 않는다
    expect(screen.queryByText(/이 탭에서만 유지됩니다/)).toBeNull();
  });

  it("다른 파일은 받지 않고 목록을 그대로 둔다", async () => {
    store(["AAPL", "Apple"]);
    renderList();
    const files = [new File(['{"watchlist":[]}'], "other.json")];
    fireEvent.change(screen.getByLabelText("백업 파일"), { target: { files } });
    await vi.waitFor(() =>
      expect(screen.getByRole("status").textContent).toBe("chartline 에서 내보낸 파일이 아닙니다."),
    );
    expect(cards()).toHaveLength(1);
  });

  it("비어 있으면 요청하지 않고 추가하는 방법을 알린다", async () => {
    const fetchMock = renderList();
    await settle(60_000);
    expect(screen.getByText(/차트를 열고 "관심종목 추가"/)).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("빼는 동안에도 나머지 시세는 그대로다", async () => {
    store(["005930.KS", "삼성전자"], ["AAPL", "Apple"]);
    const fetchMock = renderList();
    await settle();
    fetchMock.mockImplementation(() => new Promise(() => {}));
    fireEvent.click(screen.getByRole("button", { name: "삼성전자 빼기" }));
    await settle();

    expect(cards()).toEqual([["Apple", "342.43", "-0.26%", timeText(AT)]]);
    expect(codes(fetchMock)).toEqual(["005930.KS,AAPL", "AAPL"]);
    expect(JSON.parse(localStorage.getItem(KEY)!)).toEqual([{ code: "AAPL", name: "Apple" }]);

    fireEvent.click(screen.getByRole("button", { name: "Apple 빼기" }));
    expect(screen.getByText(/여기에 모입니다/)).toBeTruthy();
  });

  it("뺀 뒤의 요청이 실패해도 나머지는 마지막 값을 보여 준다", async () => {
    store(["005930.KS", "삼성전자"], ["AAPL", "Apple"]);
    const fetchMock = renderList();
    await settle();
    fetchMock.mockImplementation(async () => new Response("", { status: 502 }));
    fireEvent.click(screen.getByRole("button", { name: "삼성전자 빼기" }));
    await settle();
    expect(screen.getByRole("alert").textContent).toMatch(/새로 받지 못했습니다/);
    expect(cards()).toEqual([["Apple", "342.43", "-0.26%", timeText(AT)]]);
  });

  it("1분마다 받고, 실패하면 알리면서 목록과 마지막 값을 남긴다", async () => {
    store(["AAPL", "Apple"]);
    const fetchMock = renderList();
    await settle();
    fetchMock.mockImplementation(async () => new Response("", { status: 502 }));
    await settle(60_000);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(screen.getByRole("alert").textContent).toMatch(/새로 받지 못했습니다.*마지막으로/);
    expect(cards()[0]![1]).toBe("342.43");
  });

  it("처음부터 실패해도 목록과 링크는 쓸 수 있다", async () => {
    store(["AAPL", "Apple"]);
    renderList(vi.fn().mockImplementation(async () => new Response("", { status: 502 })));
    await settle();
    expect(screen.getByRole("alert").textContent).toBe(
      "시세를 받지 못했습니다. 1분마다 다시 시도합니다.",
    );
    expect(cards()).toEqual([["Apple", "–", "–"]]);
  });

  it("다른 탭에서 추가하면 따라간다", async () => {
    store(["AAPL", "Apple"]);
    const fetchMock = renderList();
    await settle();
    store(["AAPL", "Apple"], ["005930.KS", "삼성전자"]);
    act(() => void window.dispatchEvent(new StorageEvent("storage", { key: KEY })));
    await settle();
    expect(within(screen.getByRole("list")).getAllByRole("link")).toHaveLength(2);
    expect(codes(fetchMock)[1]).toBe("005930.KS,AAPL");
  });
});
