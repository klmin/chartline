// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { keepPush, pushOwner, pushTopics, startPush, stopPush } from "@/lib/push";

import { PushSwitch } from "./push-switch";

const ENDPOINT = "https://fcm.googleapis.com/x";
/** 서버의 공개키 세 바이트 */
const KEY = "-_8B";

/** 브라우저에 등록된 것 */
let subscription: ReturnType<typeof subscribed> | null;
let sent: [method: string, path: string, body: unknown][];
let server: { user: boolean; on: boolean; down: boolean };
const subscribe = vi.fn(async () => (subscription = subscribed(KEY)));

function subscribed(key: string) {
  const bytes = Uint8Array.from(atob(key.replace("-", "+").replace("_", "/")), (c) =>
    c.charCodeAt(0),
  );
  return {
    endpoint: ENDPOINT,
    options: { applicationServerKey: bytes.buffer },
    toJSON: () => ({ endpoint: ENDPOINT, keys: { p256dh: "p", auth: "a" } }),
    unsubscribe: vi.fn(async () => {
      subscription = null;
      return true;
    }),
  };
}

function browser(permission: NotificationPermission) {
  const pushManager = { getSubscription: async () => subscription, subscribe };
  const registration = { pushManager };
  vi.stubGlobal("PushManager", class {});
  vi.stubGlobal("Notification", { permission, requestPermission: async () => permission });
  Object.defineProperty(navigator, "serviceWorker", {
    configurable: true,
    value: {
      register: vi.fn(async () => registration),
      getRegistration: async () => registration,
      ready: Promise.resolve(registration),
    },
  });
}

beforeEach(() => {
  subscription = null;
  sent = [];
  server = { user: true, on: true, down: false };
  browser("granted");
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string | URL, init: RequestInit = {}) => {
      const { pathname } = new URL(String(input), "http://a");
      if (pathname === "/api/auth/me")
        return Response.json({
          login_enabled: true,
          user: server.user ? { id: "me", nickname: "길동", admin: false } : null,
        });
      if (init.method) {
        sent.push([init.method, pathname, JSON.parse(String(init.body))]);
        return new Response(null, { status: server.down ? 503 : 204 });
      }
      return server.on ? Response.json({ public_key: KEY }) : new Response("{}", { status: 404 });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
  delete (navigator as { serviceWorker?: unknown }).serviceWorker;
  act(() => pushOwner.update(() => null));
  act(() => pushTopics.update(() => ({ prices: true, schedule: false })));
  localStorage.clear();
});

const show = (topic: "prices" | "schedule" = "prices") =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <PushSwitch topic={topic} />
    </QueryClientProvider>,
  );
const button = () => screen.findByRole("button", { name: "꺼 놔도 알리기" });

it("켜면 이 브라우저를 서버에 알리고, 끄면 둘 다에서 지운다", async () => {
  show();
  fireEvent.click(await button());
  await screen.findByText(/앱을 닫아도 이 기기로 알립니다/);
  expect(subscribe).toHaveBeenCalledWith({ userVisibleOnly: true, applicationServerKey: KEY });
  expect(sent).toEqual([
    [
      "PUT",
      "/api/me/push",
      {
        user_id: "me",
        endpoint: ENDPOINT,
        keys: { p256dh: "p", auth: "a" },
        topics: { prices: true, schedule: false },
      },
    ],
  ]);

  fireEvent.click(await button());
  await waitFor(() => expect(screen.queryByText(/앱을 닫아도/)).toBeNull());
  expect(sent[1]).toEqual(["POST", "/api/me/push/off", { endpoint: ENDPOINT }]);
  expect(subscription).toBeNull();
});

it("허락하지 않거나 서버가 받지 않으면 켜지지 않는다", async () => {
  browser("denied");
  show();
  fireEvent.click(await button());
  await screen.findByText(/허락하지 않아/);
  cleanup();

  browser("granted");
  server.down = true;
  show();
  fireEvent.click(await button());
  await screen.findByText(/켜지 못했습니다/);
  expect([pushOwner.current().value, subscription]).toEqual([null, null]);
  expect(sent.map(([, path]) => path)).toEqual(["/api/me/push", "/api/me/push/off"]);
});

it("로그인하지 않았거나 서버가 보내지 않으면 단추가 없다", async () => {
  server.user = false;
  show();
  await screen.findByText(/로그인하면/);
  cleanup();
  server = { ...server, user: true, on: false };
  const { container } = show();
  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(3));
  expect(container.innerHTML).toBe("");
});

it("로그인이 끝나도 이 브라우저에서 끌 수 있다", async () => {
  server.user = false;
  pushOwner.update(() => "me");
  subscription = subscribed(KEY);
  show();
  fireEvent.click(await screen.findByRole("button", { name: "이 브라우저의 알림 끄기" }));
  await screen.findByText(/로그인하면/);
  expect(subscription).toBeNull();
});

it("서버와 브라우저 모두에서 지우지 못하면 켜진 것으로 두고 알린다", async () => {
  Object.assign(server, { user: false, down: true });
  pushOwner.update(() => "me");
  subscription = subscribed(KEY);
  subscription.unsubscribe.mockRejectedValueOnce(new Error("잠깐 안 됨"));
  show();
  const off = await screen.findByRole("button", { name: "이 브라우저의 알림 끄기" });
  fireEvent.click(off);
  await screen.findByText(/끄지 못했습니다/);
  expect(pushOwner.current().value).toBe("me");

  fireEvent.click(off); // 브라우저에서만 지워져도 오지 않는다
  await screen.findByText(/로그인하면/);
});

it("이어 가는 중에 끄면 끈 것으로 끝난다", async () => {
  let last: Promise<unknown> = Promise.resolve();
  const request = (_: string, work: () => Promise<unknown>) => (last = last.then(work));
  Object.defineProperty(navigator, "locks", { configurable: true, value: { request } });
  pushOwner.update(() => "me");
  subscription = subscribed(KEY);
  await Promise.all([keepPush("me"), stopPush()]);
  expect(sent.map(([, path]) => path)).toEqual(["/api/me/push", "/api/me/push/off"]);
  expect([subscription, pushOwner.current().value]).toEqual([null, null]);
  delete (navigator as { locks?: unknown }).locks;
});

it("푸시 서버가 답하지 않으면 기다리다 그만둔다", async () => {
  vi.useFakeTimers();
  subscribe.mockReturnValueOnce(new Promise(() => {}));
  const started = expect(startPush("me", "prices")).rejects.toThrow();
  await vi.advanceTimersByTimeAsync(10_000);
  await started;
  vi.useRealTimers();
  expect(pushOwner.current().value).toBeNull();
});

it("아이폰에서는 홈 화면에 추가하라고 알린다", async () => {
  vi.stubGlobal("PushManager", undefined);
  delete (window as { PushManager?: unknown }).PushManager;
  vi.spyOn(navigator, "userAgent", "get").mockReturnValue("Mozilla/5.0 (iPhone; CPU iPhone OS 26)");
  show();
  await screen.findByText(/홈 화면에 추가하고/);
  vi.restoreAllMocks();
});

it("다시 열면 이어 가고, 서버의 키가 바뀌었으면 새로 등록한다", async () => {
  pushOwner.update(() => "me");
  const old = (subscription = subscribed("AAAA"));
  await keepPush("me");
  expect(old.unsubscribe).toHaveBeenCalled();
  expect(sent.map(([method]) => method)).toEqual(["PUT"]);

  await keepPush("me");
  expect(subscribe).toHaveBeenCalledTimes(1);
});

it("다른 사람이 로그인하거나 로그아웃하면 연결이 안 돼도 이 브라우저에서 끊는다", async () => {
  pushOwner.update(() => "other");
  subscription = subscribed(KEY);
  server.down = true;
  await keepPush("me");
  expect([subscription, pushOwner.current().value]).toEqual([null, null]);

  await stopPush(); // 켜지 않은 사람의 로그아웃에서는 아무것도 부르지 않는다
  expect(sent).toHaveLength(1);
});

it("가격 알림을 켜 둔 채 일정을 켜고 끄면 가격 알림은 남는다", async () => {
  pushOwner.update(() => "me"); // 고르기 전에 켠 사람
  subscription = subscribed(KEY);
  const chosen = () => sent.map(([, , body]) => (body as { topics?: object }).topics);
  show("schedule");
  const schedule = await screen.findByRole("button", { name: "내 종목 일정 미리 알리기" });
  expect(schedule.getAttribute("aria-pressed")).toBe("false");

  server.down = true;
  fireEvent.click(schedule);
  await screen.findByText(/켜지 못했습니다/);
  expect([pushOwner.current().value, subscription === null]).toEqual(["me", false]);

  server.down = false;
  fireEvent.click(schedule);
  await screen.findByText(/전 거래일 아침 8시 30분쯤/);
  await keepPush("me");
  fireEvent.click(schedule);
  await waitFor(() => expect(schedule.getAttribute("aria-pressed")).toBe("false"));
  const both = { prices: true, schedule: true };
  expect(chosen()).toEqual([both, both, both, { prices: true, schedule: false }]);
  expect(subscription).not.toBeNull();
});
