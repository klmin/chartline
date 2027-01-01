// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { bandOf, MarketSentiment } from "./market-sentiment";

const SENTIMENT = {
  source: "yfinance",
  as_of: "2026-12-24",
  score: 6.3,
  week_ago: 5,
  month_ago: 3.2,
  factors: [
    { name: "추세", basis: "S&P 500 이 125일 평균보다 높은 정도", value: 0.012, score: 1.9 },
    { name: "변동성", basis: "VIX", value: -0.2, score: 10 },
  ],
};

function renderCard(response: () => Response) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => response()),
  );
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MarketSentiment />
    </QueryClientProvider>,
  );
}
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("점수와 다섯 값, 참고값이라는 안내를 보인다", async () => {
  renderCard(() => Response.json(SENTIMENT));
  const score = (await screen.findByText("6.3")).parentElement;
  expect(score?.textContent).toBe(
    "6.3 / 10 탐욕 2026-12-24 종가 기준 · 5거래일 전 5.0 · 21거래일 전 3.2",
  );
  expect(screen.getAllByRole("row").map((row) => row.textContent)).toEqual([
    "항목공포~탐욕점수값",
    "추세S&P 500 이 125일 평균보다 높은 정도1.9+1.2%",
    "변동성VIX10.0-20.0%",
  ]);
  expect(screen.getByRole<HTMLMeterElement>("meter", { name: "추세" }).value).toBe(1.9);
  expect(screen.getByText(/매매 신호가 아닙니다.*CNN.*BofA 지표와도 다릅니다/)).toBeTruthy();
  const intro = screen.getByText(/직접 계산한 0~10 점/).textContent;
  expect(intro).toMatch(/0 에 가까울수록.*공포.*10 에 가까울수록.*탐욕/);
});

it.each([
  [0, "rotate(-90deg)"],
  [5, "rotate(0deg)"],
  [10, "rotate(90deg)"],
])("바늘은 공포 0 이면 왼쪽, 탐욕 10 이면 오른쪽을 가리킨다(%s)", async (score, transform) => {
  renderCard(() => Response.json({ ...SENTIMENT, score }));
  await screen.findByText(score.toFixed(1), { selector: "strong" });
  expect(document.querySelector<SVGGElement>(".dial g")?.style.transform).toBe(transform);
});

it("받지 못하면 알린다", async () => {
  renderCard(() => Response.json({ detail: "장애" }, { status: 502 }));
  expect((await screen.findByRole("alert")).textContent).toContain("계산하지 못했습니다");
});

it("한국을 고르면 한국의 값을 받고, CNN 링크는 미국에만 둔다", async () => {
  renderCard(() => Response.json(SENTIMENT));
  await screen.findByText("6.3");
  expect(screen.getByRole("link", { name: /CNN/ })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "한국" }));
  await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
  const asked = vi.mocked(fetch).mock.calls.map(([url]) => new URL(String(url)).searchParams);
  expect(asked.map((query) => query.get("market"))).toEqual(["us", "kr"]);
  expect(screen.queryByRole("link", { name: /CNN/ })).toBeNull();
});

it("구간 이름", () => {
  expect([0, 1.9, 2, 4, 5.9, 6, 8, 10].map(bandOf)).toEqual([
    "극단적 공포",
    "극단적 공포",
    "공포",
    "중립",
    "중립",
    "탐욕",
    "극단적 탐욕",
    "극단적 탐욕",
  ]);
});
