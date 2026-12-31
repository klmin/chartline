// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { Component, type ReactNode } from "react";
import { afterEach, expect, it, vi } from "vitest";

import { VisitReport } from "./visit-report";

vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("NOT_FOUND");
  },
}));

const STATS = {
  visitors: 5,
  views: 1200,
  daily_limit: 1000,
  days: [
    { day: "2027-01-09", visitors: 1, views: 1000 },
    { day: "2027-01-10", visitors: 4, views: 200 },
  ],
  top: {
    source: [
      { key: "google.com", count: 3 },
      { key: "direct", count: 1 },
    ],
    path: [
      { key: "/chart", count: 9 },
      { key: "/new", count: 2 },
    ],
    symbol: [{ key: "005930.KS", count: 7 }],
    country: [
      { key: "KR", count: 4 },
      { key: "ZZ", count: 1 },
    ],
    device: [{ key: "PC", count: 5 }],
    browser: [],
  },
};
const log = (id: number) => ({
  id,
  at: "2027-01-10T15:04:05Z",
  ip: `203.0.113.${id}`,
  path: "/",
  source: null,
  country: "KR",
  device: "PC",
  browser: "크롬",
});

class Boundary extends Component<{ children: ReactNode }> {
  override state = { message: "" };
  static getDerivedStateFromError = (error: Error) => ({ message: error.message });
  override render = () => this.state.message || this.props.children;
}

function renderPage(respond: (url: URL) => Response) {
  const fetchMock = vi.fn(async (url: URL) => respond(url));
  vi.stubGlobal("fetch", fetchMock);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Boundary>
        <VisitReport />
      </Boundary>
    </QueryClientProvider>,
  );
  return fetchMock;
}

const admin = (url: URL) => {
  if (url.pathname === "/api/admin/visits") return Response.json(STATS);
  return url.searchParams.has("before")
    ? Response.json({ items: [log(1)], next_before: null })
    : Response.json({ items: [log(3), log(2)], next_before: 2 });
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it("관리자가 아니면 없는 주소로 보인다", async () => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  const fetchMock = renderPage(() => new Response("", { status: 404 }));
  expect(screen.queryByText(/방문|관리/)).toBeNull(); // 답을 받기 전에도 알리지 않는다
  await screen.findByText("NOT_FOUND");
  expect(fetchMock).toHaveBeenCalledTimes(1);
});

it("장애는 없는 주소와 구별한다", async () => {
  renderPage(() => new Response("", { status: 503 }));
  expect(await screen.findByRole("alert")).toBeTruthy();
});

it("합계와 순위를 이름으로 보이고, 상한에 닿은 날을 알린다", async () => {
  const fetchMock = renderPage(admin);
  const list = async (name: string) =>
    within(await screen.findByRole("region", { name }))
      .getAllByRole("listitem")
      .map((item) => item.textContent);

  expect((await screen.findByRole("region", { name: "합계" })).textContent).toContain("1,200");
  expect(await list("유입 경로")).toEqual(["google.com3번", "직접 입력·즐겨찾기1번"]);
  expect(await list("많이 본 화면")).toEqual(["차트9번", "/new2번"]);
  expect(await list("나라")).toEqual(["대한민국4명", "모름1명"]);
  expect(screen.getByRole("link", { name: "005930.KS" }).getAttribute("href")).toBe(
    "/chart?code=005930.KS",
  );
  expect(screen.getByRole("alert").textContent).toContain("2027-01-09 은 하루 상한(1,000번)");

  fireEvent.click(screen.getByRole("button", { name: "30일" }));
  await waitFor(() =>
    expect(fetchMock.mock.calls.map(([url]) => url.search)).toContain("?days=30"),
  );
});

it("접속 기록을 한국 시간으로 보이고 쪽을 넘긴다", async () => {
  renderPage(admin);
  await screen.findByText("203.0.113.3");
  expect(screen.getAllByText(/00:04:05/)).toHaveLength(2);

  fireEvent.click(screen.getByRole("button", { name: "다음" }));
  await screen.findByText("203.0.113.1");
  expect(screen.queryByText("203.0.113.3")).toBeNull();
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "다음" }).disabled).toBe(true);

  fireEvent.click(screen.getByRole("button", { name: "이전" }));
  await screen.findByText("203.0.113.3");
});
