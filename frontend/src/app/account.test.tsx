// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { copyOwner } from "@/lib/owned-value";
import { accountStatus } from "@/lib/account-status";
import { notes } from "@/lib/notes";

import { Account, AccountNotices } from "./account";
import { NotePanel } from "./chart/note-panel";

type Answer = { status?: number; body?: unknown };
let answers: Record<string, Answer>;
const empty = { value: null, version: 0 };
const signedIn = { login_enabled: true, user: { id: "me", nickname: "민수" } };
const assign = vi.fn();

const show = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Account />
      <AccountNotices />
      <NotePanel code="AAPL" known />
    </QueryClientProvider>,
  );
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name, hidden: true }));
const notice = () => screen.getByRole("status", { name: "계정 알림" }).textContent;

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  answers = {
    "GET /api/auth/me": { body: signedIn },
    "GET /api/me/data": {
      body: { watchlist: empty, my_prices: empty, holdings: empty, notes: empty, sales: empty },
    },
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | URL, { method = "GET" }: RequestInit = {}) => {
      const answer = answers[`${method} ${new URL(input, "http://localhost").pathname}`];
      if (!answer) throw new TypeError("연결하지 못함");
      const { status = 200, body } = answer;
      return new Response(status === 204 ? null : JSON.stringify(body), { status });
    }),
  );
  vi.stubGlobal("location", Object.assign(new URL("http://localhost/"), { assign }));
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  assign.mockClear();
  copyOwner.update(() => null);
  notes.update(() => ({}));
  localStorage.clear();
  accountStatus.set({ asking: false, syncing: null, stuck: null, notices: [] });
});

it.each([
  ["로그인을 끈 서버", { body: { login_enabled: false, user: null } }],
  ["실패", { status: 503, body: {} }],
])("%s에서는 아무것도 보이지 않는다", async (_, answer) => {
  answers["GET /api/auth/me"] = answer;
  show();
  await waitFor(() => expect(fetch).toHaveBeenCalled());
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(screen.queryByRole("link", { name: /로그인/ })).toBeNull();
  expect(notice()).toBe("");
  expect(document.body.textContent).toContain("서버로 보내지 않습니다");
});

it("로그인하지 않았으면 단추를, 전에 로그인했으면 끝났다는 것도 알린다", async () => {
  answers["GET /api/auth/me"] = { body: { login_enabled: true, user: null } };
  show();
  const link = await screen.findByRole("link", { name: "klmin.dev 계정으로 로그인" });
  expect(link.getAttribute("href")).toMatch(/\/api\/auth\/login$/);
  expect(notice()).toBe("");
  copyOwner.update(() => "me");
  await waitFor(() => expect(notice()).toContain("다시 로그인하면 이어서 저장합니다"));
});

it("적은 것이 든 알림은 그 사람에게만 보인다", async () => {
  answers["GET /api/auth/me"] = { status: 503, body: {} };
  show();
  act(() => {
    copyOwner.update(() => "a");
    accountStatus.tell("다른 기기의 값은 13주", "a");
    accountStatus.tell("모두에게 알릴 것");
  });
  expect(notice()).toContain("13주");
  act(() => copyOwner.update(() => "b"));
  expect(notice()).not.toContain("13주");
  expect(notice()).toContain("모두에게 알릴 것");
});

it("로그아웃하면 사본을 지우고 옮겨 간다. 저장하지 못한 것이 있으면 먼저 묻는다", async () => {
  answers["POST /api/auth/logout"] = { body: { redirect_to: "https://auth.example/logout" } };
  show();
  await waitFor(() => expect(copyOwner.current().value).toBe("me"));
  await waitFor(() => expect(document.body.textContent).toContain("로그인한 계정에 저장해"));
  notes.update(() => ({ AAPL: "산 이유" }));
  press("로그아웃");
  await screen.findByRole("dialog", { name: "저장하지 못한 것이 있습니다" });
  expect(assign).not.toHaveBeenCalled();
  press("그래도 로그아웃");
  await waitFor(() => expect(assign).toHaveBeenCalledWith("https://auth.example/logout"));
  expect(notes.current().value).toEqual({});
  expect(copyOwner.current().value).toBeNull();
});

it("확인을 받고 내 데이터를 지운다. 실패하면 사본을 둔다", async () => {
  show();
  await waitFor(() => expect(copyOwner.current().value).toBe("me"));
  answers["PUT /api/me/data/notes"] = { body: { value: { AAPL: "산 이유" }, version: 1 } };
  notes.update(() => ({ AAPL: "산 이유" }));
  press("내 데이터 지우기");
  press("지우기");
  await waitFor(() => expect(notice()).toContain("지우지 못했습니다"));
  expect(notes.current().value).toEqual({ AAPL: "산 이유" });

  answers["DELETE /api/me"] = { status: 204 };
  press("내 데이터 지우기");
  press("지우기");
  await screen.findByRole("link", { name: "klmin.dev 계정으로 로그인" });
  expect(vi.mocked(fetch).mock.calls.map(([url]) => String(url))).toContainEqual(
    expect.stringMatching(/\/api\/me\?user_id=me$/),
  );
  expect(notes.current().value).toEqual({});
  expect(notice()).not.toContain("로그인이 끝났습니다");
});

it("보내다가 알릴 것이 생기면 로그아웃을 멈추고 보인 뒤, 다시 누르면 로그아웃한다", async () => {
  answers["POST /api/auth/logout"] = { body: { redirect_to: "/" } };
  show();
  await waitFor(() => expect(copyOwner.current().value).toBe("me"));
  const other = { AAPL: "다른 기기" };
  answers["PUT /api/me/data/notes"] = { status: 409, body: { value: other, version: 1 } };
  notes.update(() => ({ AAPL: "산 이유" }));
  press("로그아웃");
  await waitFor(() => expect(notice()).toContain('다른 기기의 값은 "다른 기기"'));
  await waitFor(() => expect(notice()).toContain("다시 로그아웃하세요"));
  expect(assign).not.toHaveBeenCalled();
  answers["PUT /api/me/data/notes"] = { body: { value: { AAPL: "산 이유" }, version: 2 } };
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  press("로그아웃");
  await waitFor(() => expect(assign).toHaveBeenCalledWith("/"));
});

it("로그인에 실패하고 돌아오면 알리고 주소에서 지운다", async () => {
  const replace = vi.spyOn(window.history, "replaceState").mockImplementation(() => {});
  vi.stubGlobal("location", new URL("http://localhost/?login=failed&x=1"));
  show();
  await waitFor(() => expect(notice()).toContain("로그인하지 못했습니다"));
  expect(String(replace.mock.calls[0]?.[2])).toBe("http://localhost/?x=1");
  replace.mockRestore();
});

it("주인이 있어도 맞추고 있지 않으면 계정에 저장한다고 하지 않고, 서버가 돌아오면 이어서 맞춘다", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  copyOwner.update(() => "me");
  notes.update(() => ({ AAPL: "산 이유" }));
  const me = answers["GET /api/auth/me"]!;
  answers["GET /api/auth/me"] = { status: 503 };
  show();
  await vi.advanceTimersByTimeAsync(1_000);
  expect(accountStatus.current().syncing).toBe(false);
  expect(document.body.textContent).toContain("계정에 연결되면 계정에도 저장합니다");
  expect(document.body.textContent).not.toContain("다른 기기에서도 보입니다");

  answers["GET /api/auth/me"] = me;
  answers["PUT /api/me/data/notes"] = { body: { value: { AAPL: "산 이유" }, version: 1 } };
  await vi.advanceTimersByTimeAsync(31_000);
  expect(document.body.textContent).toContain("다른 기기에서도 보입니다");
});

it("합칠지 묻는 창에서 취소하고 로그아웃하면 브라우저의 것을 두고, 실패는 창 안에 알린다", async () => {
  notes.update(() => ({ AAPL: "산 이유" }));
  show();
  const box = await screen.findByRole("dialog", { name: /합칠까요/ });
  press("취소하고 로그아웃");
  await waitFor(() => expect(box.textContent).toContain("로그아웃하지 못했습니다"));
  answers["POST /api/auth/logout"] = { body: { redirect_to: "/" } };
  press("취소하고 로그아웃");
  await waitFor(() => expect(assign).toHaveBeenCalledWith("/"));
  expect(notes.current().value).toEqual({ AAPL: "산 이유" });
  expect(copyOwner.current().value).toBeNull();
});

it("지우기에 401 이 오면(답을 잃었거나 다른 사람으로 바뀌었다) 사본을 두고, 지우지 못했다고 하지 않는다", async () => {
  show();
  await waitFor(() => expect(copyOwner.current().value).toBe("me"));
  notes.update(() => ({ AAPL: "산 이유" }));
  answers["DELETE /api/me"] = { status: 401 };
  answers["GET /api/auth/me"] = { body: { login_enabled: true, user: null } };
  press("내 데이터 지우기");
  press("지우기");
  await waitFor(() => expect(notice()).toContain("다시 로그인해 확인하세요"));
  expect(notice()).not.toContain("지우지 못했습니다");
  expect(notes.current().value).toEqual({ AAPL: "산 이유" });
});
