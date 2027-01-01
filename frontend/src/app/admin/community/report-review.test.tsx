// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { ReportReview } from "./report-review";

vi.mock("next/navigation", () => ({ notFound: vi.fn() }));
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("확인한 뒤에만 쓰기를 막는다", async () => {
  HTMLDialogElement.prototype.showModal = vi.fn();
  HTMLDialogElement.prototype.close = vi.fn();
  const item = {
    target: "comment",
    id: 3,
    post_id: 7,
    title: "제목",
    body: "광고",
    nickname: "곰",
    created_at: "2027-01-01T00:00:00Z",
    hidden: true,
    banned: false,
    reasons: { spam: 3 },
  };
  const sent: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string | URL, init: RequestInit = {}) => {
      if (init.method === "POST") {
        sent.push([new URL(url, "http://x").pathname, JSON.parse(init.body as string)]);
        return new Response(null, { status: 204 });
      }
      return Response.json(String(url).includes("reports") && sent.length === 0 ? [item] : []);
    }),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ReportReview />
    </QueryClientProvider>,
  );

  fireEvent.click(await screen.findByRole("button", { name: "지우고 쓰기 막기" }));
  expect(screen.getByText("광고나 도배 3건")).toBeDefined();
  expect(sent).toEqual([]);
  fireEvent.click(screen.getByRole("button", { name: "지우고 막기", hidden: true }));

  await screen.findByText("처리할 신고가 없습니다.");
  await waitFor(() =>
    expect(sent).toEqual([["/api/admin/community/comments/3", { remove: true, ban: true }]]),
  );
});
