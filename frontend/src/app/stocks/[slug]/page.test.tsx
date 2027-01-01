// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, within } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { sendVisit } from "@/lib/visits";

import StockPage, { generateMetadata } from "./page";

vi.mock("@/lib/visits", () => ({ sendVisit: vi.fn() }));

const props = (slug: string) => ({ params: Promise.resolve({ slug }) });
const asked: string[] = [];
const page = async (slug: string) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    {await StockPage(props(slug))}
  </QueryClientProvider>
);

beforeEach(() => {
  asked.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: URL) => {
      asked.push(input.pathname);
      return new Response(null, { status: 500 });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

it("파일에 회사 설명과 같은 묶음의 종목이 들어가고 시세는 들어가지 않는다", async () => {
  const html = renderToStaticMarkup(await page("005930"));
  expect(html).toContain("삼성전자(005930)</h1>");
  expect(html).toContain("메모리 반도체와 스마트폰");
  expect(html).toContain('href="/stocks/NVDA"');
  expect(html).not.toContain('href="/stocks/005930"');
  expect(html).not.toContain("현재 시세");
  expect(asked).toEqual([]);
});

it("열면 시세를 받고 방문을 종목 코드로 알린다. 받지 못해도 설명과 차트 링크는 남는다", async () => {
  render(await page("005930"));
  const quote = within(screen.getByRole("region", { name: "현재 시세" })).getByRole("link");
  expect(quote.getAttribute("href")).toBe("/chart?code=005930.KS");
  await vi.waitFor(() => expect(asked).toContain("/api/symbols/005930.KS/earnings"));
  expect(sendVisit).toHaveBeenCalledExactlyOnceWith("/stocks/[slug]", "005930.KS");
  expect(screen.getByRole("link", { name: "지지선·저항선 차트 보기" })).toBeTruthy();
});

it("ETF 는 실적과 회사 값을 묻지 않는다", async () => {
  render(await page("SCHD"));
  await vi.waitFor(() => expect(asked.join()).toContain("dividends"));
  expect(asked.join()).not.toMatch(/earnings|profile/);
  expect(screen.getByText("불러오는 중…")).toBeTruthy();
  await vi.waitFor(() => expect(screen.queryByText("불러오는 중…")).toBeNull());
});

it("제목, 설명, 대표 주소가 종목마다 다르다", async () => {
  expect(await generateMetadata(props("005930"))).toMatchObject({
    title: "삼성전자(005930) 주가 차트, 배당, 실적 발표일",
    alternates: { canonical: "/stocks/005930" },
  });
  expect((await generateMetadata(props("SCHD"))).title).toContain("배당(분배금)");
});
