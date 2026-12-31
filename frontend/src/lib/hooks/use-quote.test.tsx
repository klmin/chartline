// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { quoteQueries } from "@/lib/api/quotes";

import { useQuote } from "./use-quote";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it.each([
  ["잠깐 실패하면 앞의 값을 두고", 1, true],
  ["3분 넘게 실패하면 비운다", 4, false],
])("%s", async (_name, minutes, kept) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("", { status: 502 })));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const item = { code: "NVDA", unit: "price" as const, quote: null, day: null };
  const { queryKey } = quoteQueries.symbols(["NVDA"]);
  const updatedAt = Date.now() - minutes * 60_000;
  client.setQueryData(queryKey, { source: "yahoo-quote", items: [item] }, { updatedAt });
  const { result } = renderHook(() => useQuote("NVDA", true), {
    wrapper: ({ children }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    ),
  });
  expect(result.current.item).toEqual(item); // 받는 동안
  await waitFor(() => expect(client.getQueryState(queryKey)?.status).toBe("error"));
  await waitFor(() => expect(result.current.item !== undefined).toBe(kept));
});
