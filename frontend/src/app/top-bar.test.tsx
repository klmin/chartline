// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { recentSymbols } from "@/lib/recent-symbols";

import { MarketTabs } from "./market-tabs";
import { TopBar } from "./top-bar";

let path = "/";
vi.mock("next/navigation", () => ({ usePathname: () => path }));

function renderAt(at: string) {
  path = at;
  vi.stubGlobal("matchMedia", () => Object.assign(new EventTarget(), { matches: false }));
  const client = new QueryClient();
  const view = () => (
    <QueryClientProvider client={client}>
      <TopBar />
      <MarketTabs />
    </QueryClientProvider>
  );
  const { rerender } = render(view());
  return (next: string) => {
    path = next;
    rerender(view());
  };
}
const search = () => screen.getByRole<HTMLInputElement>("combobox", { name: "종목 검색" });
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const current = () =>
  screen.getAllByRole("link").filter((link) => link.getAttribute("aria-current") === "page");

it("지금 화면을 메뉴에 표시하고, 첫 화면에서만 검색에 초점을 둔다", () => {
  renderAt("/");
  expect(current().map((link) => link.textContent)).toEqual(["시황", "시황"]); // 메뉴와 탭
  expect(document.activeElement).toBe(search());
  cleanup();

  renderAt("/chart");
  expect(current()).toEqual([]);
  expect(document.activeElement).not.toBe(search());
});

it("시황판의 탭을 옮겨도 누른 탭에 초점이 남고, 다른 화면에는 탭이 없다", () => {
  const go = renderAt("/sectors");
  expect(current().map((link) => link.textContent)).toEqual(["시황", "업종"]);
  const tab = screen.getByRole("navigation", { name: "시황판" }).querySelector("a")!;
  tab.focus();
  go("/");
  expect(document.activeElement).toBe(tab);
  go("/calendar");
  expect(current().map((link) => link.textContent)).toEqual(["시황", "경제 일정"]);
  go("/chart");
  expect(screen.queryByRole("navigation", { name: "시황판" })).toBeNull();
});

it("비교 화면에는 검색을 두지 않는다. 비교에 넣을 종목을 찾는 칸이 따로 있다", () => {
  renderAt("/compare");
  expect(current().map((link) => link.textContent)).toEqual(["종목 비교"]);
  expect(screen.queryByRole("combobox")).toBeNull();
});

it("화면을 옮기면 친 글자를 지우고, 첫 화면으로 오면 검색에 초점을 둔다", () => {
  const go = renderAt("/chart");
  fireEvent.change(search(), { target: { value: "삼" } });
  expect(screen.getByText("검색 중…")).toBeTruthy();
  go("/");
  expect(screen.queryByText("검색 중…")).toBeNull();
  expect(search().value).toBe("");
  expect(document.activeElement).toBe(search());
});

it("종목을 고르면 초점을 뗀다", () => {
  recentSymbols.update(() => [{ code: "AAPL", name: "애플" }]);
  renderAt("/chart");
  search().focus();
  fireEvent.click(search());
  const option = screen.getByRole("option");
  option.addEventListener("click", (event) => event.preventDefault());
  fireEvent.click(option);
  expect(document.activeElement).toBe(document.body);
});

it('"/" 를 누르면 검색으로 간다. 글자를 넣는 칸, 조합 키, 전체 화면에서는 두지 않는다', () => {
  recentSymbols.update(() => [{ code: "AAPL", name: "애플" }]);
  renderAt("/chart");
  const press = (target: Element, init = {}) => fireEvent.keyDown(target, { key: "/", ...init });
  const field = document.body.appendChild(document.createElement("input"));
  const chip = document.body.appendChild(document.createElement("input"));
  chip.type = "checkbox";

  field.focus();
  expect(press(field)).toBe(true); // 글자가 그대로 들어간다
  expect(document.activeElement).toBe(field);
  for (const init of [
    { ctrlKey: true },
    { metaKey: true },
    { altKey: true },
    { isComposing: true },
  ])
    expect(press(document.body, init)).toBe(true);
  for (const tag of ["textarea", "select"]) {
    const other = document.body.appendChild(document.createElement(tag));
    expect(press(other)).toBe(true);
    other.remove();
  }
  Object.defineProperty(document, "fullscreenElement", { value: field, configurable: true });
  expect(press(document.body)).toBe(true);
  Object.defineProperty(document, "fullscreenElement", { value: null, configurable: true });
  expect(document.activeElement).toBe(field);

  chip.focus();
  expect(press(chip)).toBe(false); // 검색 칸에 "/" 가 들어가지 않는다
  expect(document.activeElement).toBe(search());
  expect(screen.getByRole("option").textContent).toContain("애플"); // 최근 본 종목을 연다
  field.remove();
  chip.remove();
});
