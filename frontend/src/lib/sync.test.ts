// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { Holding } from "./holdings";

const KINDS = ["watchlist", "my_prices", "holdings", "notes", "sales"];
const own = (quantity: number, price = 10): Holding => ({ code: "A", name: "A", quantity, price });
const later = (ms = 10_000) => vi.advanceTimersByTimeAsync(ms);

/** 계정마다 값과 번호를 두는 서버. fail 이 있으면 저장하기 전에, lose 면 저장한 뒤에 실패한다 */
function createServer() {
  const accounts: Record<string, Record<string, { value: unknown; version: number }>> = {};
  const of = (id: string) =>
    (accounts[id] ??= Object.fromEntries(KINDS.map((k) => [k, { value: null, version: 0 }])));
  return {
    user: "me" as string | null,
    fail: undefined as number | undefined,
    lose: false,
    puts: [] as string[],
    hold: undefined as Promise<void> | undefined,
    of,
    /** 다른 기기가 저장한 것 */
    set(kind: string, value: unknown, id = "me") {
      of(id)[kind] = { value, version: of(id)[kind]!.version + 1 };
    },
  };
}
let server: ReturnType<typeof createServer>;
let stops: (() => void)[] = [];

/** 새로 연 탭. 모듈을 새로 읽어 메모리의 것은 사라지고 localStorage 만 남는다 */
async function openTab(user = server.user!) {
  vi.resetModules();
  const [{ createSync }, copy, { createAccountStatus }, { ApiError }] = await Promise.all([
    import("./sync"),
    import("./account-copy"),
    import("./account-status"),
    import("./api/client"),
  ]);
  const [{ holdings, buyMore, setHolding, tradeHolding }, { notes }, { watchlist }] =
    await Promise.all([import("./holdings"), import("./notes"), import("./watchlist")]);
  const status = createAccountStatus();
  const refuse = () => {
    if (server.fail !== undefined) throw new ApiError(server.fail, "실패");
    if (server.user === null) throw new ApiError(401, "실패");
  };
  const sync = createSync({
    userId: user,
    values: copy.createSyncedValues(),
    status,
    whoami: async () => {
      if (server.fail === 0) throw new ApiError(0, "오프라인");
      return server.user;
    },
    api: {
      data: async () => {
        refuse();
        return structuredClone(server.of(server.user!));
      },
      put: async (userId, kind, value, version) => {
        server.puts.push(kind);
        const sent = structuredClone(value);
        await server.hold;
        refuse();
        if (server.user !== userId) throw new ApiError(401, "다른 사람이다");
        const entry = server.of(server.user!)[kind]!;
        if (entry.version !== version) return { ...structuredClone(entry), conflict: true };
        server.of(server.user!)[kind] = { value: sent, version: version + 1 };
        if (server.lose) throw new ApiError(0, "답을 받지 못했다");
        return { value: sent, version: version + 1, conflict: false };
      },
    },
  });
  const stop = sync.start();
  stops.push(stop);
  return {
    sync,
    status,
    stop,
    holdings,
    notes,
    watchlist,
    owner: copy.copyOwner,
    buy: (quantity: number) =>
      holdings.update((all) => tradeHolding(all, "A", (now) => buyMore(now, quantity, 10))),
    set: (item: Holding) => holdings.update((all) => setHolding(all, item)),
    quantity: () => holdings.current().value[0]?.quantity,
  };
}
const saved = (kind: string, id = "me") => server.of(id)[kind]!.value;
const comeBack = () => window.dispatchEvent(new Event("focus"));

beforeEach(() => {
  vi.useFakeTimers();
  localStorage.clear();
  server = createServer();
  server.set("holdings", [own(10)]);
});
afterEach(() => {
  stops.forEach((stop) => stop());
  stops = [];
  vi.useRealTimers();
});

it("받아서 보이고, 바꾸면 바로 적용한 뒤 바뀐 종류만 보낸다", async () => {
  const tab = await openTab();
  await later();
  expect(tab.quantity()).toBe(10);
  expect(server.puts).toEqual([]);
  tab.buy(5);
  expect(tab.quantity()).toBe(15);
  await later();
  expect(saved("holdings")).toEqual([own(15)]);
  expect(server.puts).toEqual(["holdings"]);
});

it("409 면 다른 기기의 것 위에 내 변경만 다시 얹고, 같은 것을 고쳤으면 알린다", async () => {
  const tab = await openTab();
  await later();
  server.set("holdings", [own(13), { ...own(1), code: "B", name: "B" }]);
  tab.buy(5);
  await later();
  expect(saved("holdings")).toEqual([own(18), { ...own(1), code: "B", name: "B" }]);
  expect(tab.quantity()).toBe(18);
  expect(tab.status.current().notices[0]).toContain("보유 종목 A");
});

it("보내는 동안 바꾼 것은 모아서 다음에 보낸다", async () => {
  const tab = await openTab();
  await later();
  let release = () => {};
  server.hold = new Promise((resolve) => (release = resolve));
  tab.buy(1);
  await later();
  tab.buy(2);
  tab.buy(3);
  await later();
  expect(server.puts).toHaveLength(1);
  release();
  await later();
  expect(saved("holdings")).toEqual([own(16)]);
  expect(server.puts).toHaveLength(2);
});

it("오프라인이면 화면에 두고 다시 보내며, 그동안의 다른 기기 변경과 합친다", async () => {
  const tab = await openTab();
  await later();
  server.fail = 0;
  tab.buy(5);
  await later();
  expect(tab.quantity()).toBe(15);
  expect(tab.status.current().stuck).toContain("아직 저장하지 못한");
  server.set("holdings", [own(20)]);
  server.fail = undefined;
  await later(70_000);
  expect(saved("holdings")).toEqual([own(25)]);
  expect(tab.status.current().stuck).toBeNull();
});

it("저장은 됐는데 답만 받지 못했으면 두 번 더하지 않는다", async () => {
  const tab = await openTab();
  await later();
  server.lose = true;
  tab.buy(5);
  await later(1_000);
  tab.buy(1);
  server.lose = false;
  await later();
  expect(saved("holdings")).toEqual([own(16)]);
  expect(tab.status.current().notices).toEqual([]);
});

it("보내지 못하고 새로 고쳐도 바꾼 것만 다시 얹는다", async () => {
  const first = await openTab();
  await later();
  server.fail = 503;
  first.notes.update((all) => ({ ...all, A: "메모" }));
  first.stop();
  server.fail = undefined;
  server.set("notes", { B: "다른 기기" });
  server.set("holdings", [own(11)]);

  const second = await openTab();
  await later();
  expect(saved("notes")).toEqual({ A: "메모", B: "다른 기기" });
  expect(second.quantity()).toBe(11);
  expect(server.puts.filter((kind) => kind === "holdings")).toEqual([]);
});

it("창에 돌아오면 다른 기기의 변경을 받고, 보내지 못한 것은 남긴다", async () => {
  const tab = await openTab();
  await later();
  server.set("holdings", [own(12)]);
  tab.notes.update(() => ({ A: "메모" }));
  comeBack();
  await later();
  expect(tab.quantity()).toBe(12);
  expect(saved("notes")).toEqual({ A: "메모" });
});

it("서버가 거절한 값은 되풀이해 보내지 않고 계속 알리며, 고치면 다시 보낸다", async () => {
  const tab = await openTab();
  await later();
  server.fail = 422;
  tab.buy(1);
  await later(300_000);
  expect(server.puts).toHaveLength(1);
  expect(tab.status.current().stuck).toContain("보유 종목");
  server.fail = undefined;
  tab.buy(1);
  await later();
  expect(saved("holdings")).toEqual([own(12)]);
  expect(tab.status.current().stuck).toBeNull();
});

it("로그인이 끝나면 멈추고 사본과 보내지 못한 것을 남겨, 다시 로그인하면 보낸다", async () => {
  const tab = await openTab();
  await later();
  server.user = null;
  tab.buy(5);
  await later(300_000);
  expect(server.puts).toEqual([]);
  expect([tab.quantity(), tab.owner.current().value]).toEqual([15, "me"]);
  tab.stop();
  server.user = "me";
  await openTab();
  await later();
  expect(saved("holdings")).toEqual([own(15)]);
});

it("다른 기기에서 데이터를 지웠으면 사본에서 되살려 올리지 않는다", async () => {
  const tab = await openTab();
  await later();
  server.of("me").holdings = { value: null, version: 0 };
  tab.buy(5);
  await later(1_000);
  server.user = null;
  await later(300_000);
  expect(saved("holdings")).toBeNull();
  expect(server.puts).toHaveLength(1);
});

it("로그인 전에 적은 것은 묻기 전에 보내지 않고, 답한 대로 합치거나 지운다", async () => {
  for (const [join, notes, count] of [
    [true, { B: "브라우저", A: "계정" }, 2],
    [false, { A: "계정" }, 0],
  ] as const) {
    localStorage.clear();
    server = createServer();
    server.set("notes", { A: "계정" });
    localStorage.setItem("chartline.notes", JSON.stringify({ A: "다르다", B: "브라우저" }));
    const tab = await openTab();
    await later();
    expect(tab.status.current().asking).toBe(true);
    expect([server.puts, tab.owner.current().value]).toEqual([[], null]);
    tab.sync.answer(join);
    await later();
    expect(tab.status.current().asking).toBe(false);
    expect(saved("notes")).toEqual(notes);
    expect(tab.notes.current().value).toEqual(notes);
    expect(tab.status.current().notices).toHaveLength(count); // 합쳤다는 것과, 계정의 것을 남긴 A
    tab.stop();
  }
});

it("다른 사람의 사본은 섞지 않고, 그 사람이 보내지 못한 것은 다시 로그인할 때 보낸다", async () => {
  const mine = await openTab();
  await later();
  server.fail = 503;
  mine.buy(5);
  mine.stop();
  server.fail = undefined;

  server.user = "other";
  server.set("notes", { B: "남의 것" }, "other");
  const theirs = await openTab();
  await later();
  expect(theirs.status.current().asking).toBe(false);
  expect(theirs.holdings.current().value).toEqual([]);
  expect(saved("holdings", "other")).toBeNull();
  theirs.stop();

  server.user = "me";
  const again = await openTab();
  await later();
  expect(saved("holdings")).toEqual([own(15)]);
  expect(again.notes.current().value).toEqual({});
  expect(Object.keys(localStorage).filter((key) => key.includes("unsent"))).toEqual([]);
});

it("다른 탭에서 다른 사람으로 바뀌었으면 그 계정에 보내지 않는다", async () => {
  const tab = await openTab();
  await later();
  server.user = "other";
  tab.buy(5);
  await later();
  expect(server.puts).toEqual([]);
});

it("두 탭에서 바꾼 것이 모두 남고, 한 탭이 닫혀도 다른 탭이 보낸다", async () => {
  const [a, b] = [await openTab(), await openTab()];
  await later();
  a.buy(1);
  b.buy(2);
  await later();
  expect(saved("holdings")).toEqual([own(13)]);
  expect([a.quantity(), b.quantity()]).toEqual([13, 13]);

  a.buy(4);
  a.stop();
  window.dispatchEvent(new StorageEvent("storage", { key: "chartline.holdings" }));
  await later();
  expect(saved("holdings")).toEqual([own(17)]);
});

it("로그아웃하면 사본과 주인을 지우고, 열려 있던 다른 탭이 빈 사본을 보내지 않는다", async () => {
  localStorage.setItem("chartline.theme", '"dark"');
  const [a, b] = [await openTab(), await openTab()];
  await later();
  a.buy(1);
  expect(await a.sync.flush()).toBe(true);
  await a.sync.leave(async () => {
    server.user = null;
  });
  await later();
  expect(Object.keys(localStorage)).toEqual(["chartline.theme"]);

  server.user = "me"; // 쿠키가 남아 있던 경우
  window.dispatchEvent(new StorageEvent("storage", { key: "chartline.holdings" }));
  comeBack();
  await later();
  expect(saved("holdings")).toEqual([own(11)]);
  expect(b.quantity()).toBe(11);
});

it("보내지 못했으면 로그아웃하기 전에 알 수 있고, 로그아웃이 실패하면 사본을 둔다", async () => {
  const tab = await openTab();
  await later();
  server.fail = 0;
  tab.buy(1);
  expect(await tab.sync.flush()).toBe(false);
  await expect(tab.sync.leave(() => Promise.reject(new Error("실패")))).rejects.toThrow();
  expect(tab.quantity()).toBe(11);
  server.fail = undefined;
  await later(70_000);
  expect(saved("holdings")).toEqual([own(11)]);
});
