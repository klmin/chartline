// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { TopBar } from "./top-bar";

let path = "/";
vi.mock("next/navigation", () => ({ usePathname: () => path }));

function renderAt(at: string) {
  path = at;
  vi.stubGlobal("matchMedia", () => Object.assign(new EventTarget(), { matches: false }));
  render(
    <QueryClientProvider client={new QueryClient()}>
      <TopBar />
    </QueryClientProvider>,
  );
}
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const current = () =>
  screen.getAllByRole("link").filter((link) => link.getAttribute("aria-current") === "page");

it("지금 화면을 메뉴에 표시하고, 첫 화면에서만 검색에 초점을 둔다", () => {
  renderAt("/");
  expect(current().map((link) => link.textContent)).toEqual(["시황"]);
  expect(document.activeElement).toBe(screen.getByRole("combobox", { name: "종목 검색" }));
  cleanup();

  renderAt("/chart");
  expect(current()).toEqual([]);
  expect(document.activeElement).not.toBe(screen.getByRole("combobox", { name: "종목 검색" }));
});

it("비교 화면에는 검색을 두지 않는다. 비교에 넣을 종목을 찾는 칸이 따로 있다", () => {
  renderAt("/compare");
  expect(current().map((link) => link.textContent)).toEqual(["종목 비교"]);
  expect(screen.queryByRole("combobox")).toBeNull();
});
