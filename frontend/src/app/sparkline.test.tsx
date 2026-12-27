// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { useTrends } from "@/lib/hooks/use-trends";

import { Sparkline } from "./sparkline";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const line = (values: number[]) =>
  render(<Sparkline values={values} />)
    .container.querySelector("polyline")
    ?.getAttribute("points");

it("가장 낮은 값을 바닥에, 가장 높은 값을 꼭대기에 둔다", () => {
  expect(line([1, 3, 2])).toBe("0.0,28.0 50.0,0.0 100.0,14.0");
});

it("값이 모두 같으면 가운데에 긋고, 둘보다 적으면 그리지 않는다", () => {
  expect(line([5, 5])).toBe("0.0,14.0 100.0,14.0");
  expect(line([5])).toBeUndefined();
});

it("종목들의 종가를 한 번에 받는다. 종목이 없으면 부르지 않는다", async () => {
  const fetchMock = vi.fn(async (url: URL) => {
    void url;
    return Response.json({ source: "x", items: [{ code: "A", closes: [1, 2] }] });
  });
  vi.stubGlobal("fetch", fetchMock);
  function Closes({ codes }: { codes: string[] }) {
    return <p>{useTrends(codes)?.get("A")?.join("-")}</p>;
  }
  const { container } = render(
    <QueryClientProvider client={new QueryClient()}>
      <Closes codes={[]} />
      <Closes codes={["A", "B"]} />
    </QueryClientProvider>,
  );
  await waitFor(() => expect(container.textContent).toBe("1-2"));
  expect(fetchMock.mock.calls.map(([url]) => url.searchParams.get("codes"))).toEqual(["A,B"]);
});

it("비어 온 종목이 있으면 5분 뒤 다시 받고, 새 요청이 실패해도 있던 선을 둔다", async () => {
  vi.useFakeTimers();
  const settle = async (ms = 0) => {
    await act(() => vi.advanceTimersByTimeAsync(ms));
    for (let i = 0; i < 3; i++) await act(() => vi.advanceTimersByTimeAsync(10));
  };
  let closes: number[] = [];
  const fetchMock = vi.fn(async (): Promise<Response> =>
    Response.json({ source: "x", items: [{ code: "A", closes }] }),
  );
  vi.stubGlobal("fetch", fetchMock);
  function Closes({ codes }: { codes: string[] }) {
    return <p>{useTrends(codes)?.get("A")?.join("-")}</p>;
  }
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = (codes: string[]) => (
    <QueryClientProvider client={client}>
      <Closes codes={codes} />
    </QueryClientProvider>
  );
  const { container, rerender } = render(view(["A"]));
  await settle();
  expect(container.textContent).toBe("");
  closes = [1, 2];
  await settle(300_000);
  expect(container.textContent).toBe("1-2");
  await settle(600_000);
  expect(fetchMock).toHaveBeenCalledTimes(2); // 다 받았으면 한 시간 둔다

  fetchMock.mockRejectedValue(new TypeError("offline"));
  rerender(view(["A", "B"]));
  await settle();
  expect(fetchMock).toHaveBeenCalledTimes(3);
  expect(container.textContent).toBe("1-2");
});
