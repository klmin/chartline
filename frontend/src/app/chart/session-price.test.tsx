// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { timeText } from "@/lib/market-overview";

import { SessionPrice } from "./session-price";

const AT = "2026-12-30T21:00:01Z";
const LATER = "2026-12-30T22:10:00Z";

async function show(quote: object | null) {
  const fetchMock = vi.fn(async () =>
    Response.json({ source: "yahoo-quote", items: [{ code: "NVDA", unit: "price", quote }] }),
  );
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const { container } = render(
    <QueryClientProvider client={client}>
      <SessionPrice code="NVDA" />
    </QueryClientProvider>,
  );
  await waitFor(() => expect(client.isFetching()).toBe(0));
  return container;
}
const quote = (session: string | null, extended: object | null = null) => ({
  price: 136.67,
  change: -3.44,
  change_rate: -0.0246,
  at: AT,
  session,
  extended,
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("SessionPrice", () => {
  it("시간외 가격은 정규장 종가 대비 등락, 시각과 함께 보인다", async () => {
    await show(quote("post", { price: 135.98, change_rate: -0.005049, at: LATER }));
    const label = await screen.findByText("애프터마켓");
    expect(label.closest("p")?.textContent).toBe(
      `애프터마켓 135.98 -0.50% ${timeText(LATER)} 정규장 종가 대비`,
    );
  });

  it.each([
    ["regular", "정규장"],
    ["closed", "장 마감"],
  ])("%s 이면 이름과 시세 시각만 적는다", async (session, label) => {
    const container = await show(quote(session));
    await waitFor(() => expect(container.textContent).toBe(`${label} · 시세 ${timeText(AT)}`));
  });

  it("모르거나 받지 못하면 비운다", async () => {
    expect((await show(quote(null))).textContent).toBe("");
    expect((await show(null)).textContent).toBe("");
  });
});
