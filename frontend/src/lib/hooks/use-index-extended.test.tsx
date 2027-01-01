// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { QuoteCard } from "@/app/quote-card";

import { useIndexExtended } from "./use-index-extended";

const AT = "2026-12-31T21:12:00Z";
const quote = { price: 723, change: -7, change_rate: -0.009, at: AT };
const items = [
  {
    code: "SPY",
    unit: "price",
    quote: { ...quote, session: "post", extended: { price: 722, change_rate: 0.0012, at: AT } },
  },
  { code: "QQQ", unit: "price", quote: { ...quote, session: "closed", extended: null } },
];

function Cards() {
  const extended = useIndexExtended();
  return ["^GSPC", "^NDX"].map((code) => (
    <QuoteCard
      key={code}
      code={code}
      name={code}
      unit="price"
      quote={{ ...quote, session: null, extended: null }}
      extended={extended.get(code)}
    />
  ));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("시간외에는 지수의 카드에 ETF 의 등락을 ETF 이름과 함께 보인다", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Response.json({ source: "test", items })),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Cards />
    </QueryClientProvider>,
  );
  const row = (await screen.findByText("애프터마켓")).closest(".extended")!;
  expect(row.textContent).toContain("SPY +0.12%");
  expect(row.textContent).not.toContain("722"); // ETF 의 가격을 지수의 값으로 읽지 않게
  expect(screen.getAllByText("애프터마켓")).toHaveLength(1);
});
