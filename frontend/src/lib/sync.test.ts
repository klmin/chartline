// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { Holding } from "./holdings";
import { parseNotes } from "./notes";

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
    /** 받기의 답이 늦게 온다 */
    late: undefined as Promise<void> | undefined,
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
  const [
    { createSync },
    { createSyncedValues },
    { copyOwner },
    { createAccountStatus },
    { ApiError },
  ] = await Promise.all([
    import("./sync"),
    import("./account-copy"),
    import("./owned-value"),
    import("./account-status"),
    import("./api/client"),
  ]);
  const [{ holdings, buyMore, tradeHolding }, { notes }, { watchlist }, { myPrices }] =
    await Promise.all([
      import("./holdings"),
      import("./notes"),
      import("./watchlist"),
      import("./my-prices"),
    ]);
  const status = createAccountStatus();
  const refuse = () => {
    if (server.fail !== undefined) throw new ApiError(server.fail, "실패");
    if (server.user === null) throw new ApiError(401, "실패");
  };
  const create = (userId: string) =>
    createSync({
      userId,
      values: createSyncedValues(),
      status,
      whoami: async () => {
        if (server.fail === 0) throw new ApiError(0, "오프라인");
        return server.user;
      },
      api: {
        data: async () => {
          refuse();
          const data = structuredClone(server.of(server.user!));
          await server.late;
          return data;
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
  const sync = create(user);
  const stop = sync.start();
  stops.push(stop);
  return {
    /** 새로 열지 않은 채 다른 탭의 로그인을 알고 사람을 바꾼다 */
    signIn: (userId: string) => {
      stop();
      stops.push(create(userId).start());
    },
    sync,
    status,
    stop,
    holdings,
    notes,
    watchlist,
    myPrices,
    owner: copyOwner,
    buy: (quantity: number) =>
      holdings.update((all) => tradeHolding(all, "A", (now) => buyMore(now, quantity, 10))),
    quantity: () => holdings.current().value[0]?.quantity,
  };
}
const saved = (kind: string, id = "me") => server.of(id)[kind]!.value;
const comeBack = () => window.dispatchEvent(new Event("focus"));

const storageEvent = (key: string) => window.dispatchEvent(new StorageEvent("storage", { key }));

/** 브라우저에 쓰지 못하게 하고, 되돌리는 함수를 준다 */
function blockStorage() {
  const full = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new DOMException("가득 참", "QuotaExceededError");
  });
  return () => full.mockRestore();
}

beforeEach(() => {
  // 탭끼리 알리는 길. 새로 연 탭까지 이 테스트의 탭에만 닿는다
  const channels: Channel[] = [];
  class Channel extends EventTarget {
    constructor(readonly name: string) {
      super();
      channels.push(this);
    }
    postMessage(data: unknown) {
      for (const other of channels)
        if (other !== this && other.name === this.name)
          other.dispatchEvent(new MessageEvent("message", { data: structuredClone(data) }));
    }
  }
  vi.stubGlobal("BroadcastChannel", Channel);
  // 잠금은 탭끼리 함께 쓴다
  let tail: Promise<unknown> = Promise.resolve();
  const request = (_: string, work: () => Promise<unknown>) => {
    const done = tail.then(work, work);
    tail = done.catch(() => {});
    return done;
  };
  Object.defineProperty(navigator, "locks", { configurable: true, value: { request } });
  vi.useFakeTimers();
  localStorage.clear();
  server = createServer();
  server.set("holdings", [own(10)]);
});
afterEach(() => {
  stops.forEach((stop) => stop());
  stops = [];
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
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

it("409 면 다른 기기의 것 위에 바꾼 항목만 얹고, 같은 항목이면 내 값을 남기고 상대 값을 알린다", async () => {
  const tab = await openTab();
  await later();
  server.set("holdings", [own(13), { ...own(1), code: "B", name: "B" }]);
  tab.buy(5);
  await later();
  expect(saved("holdings")).toEqual([own(15), { ...own(1), code: "B", name: "B" }]);
  expect(tab.quantity()).toBe(15);
  expect(tab.status.current().notices[0]?.text).toContain("A: 다른 기기의 값은 13주, 10달러");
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
  server.set("notes", { B: "다른 기기" });
  server.fail = undefined;
  await later(70_000);
  expect(saved("holdings")).toEqual([own(15)]);
  comeBack();
  await later();
  expect(tab.notes.current().value).toEqual({ B: "다른 기기" });
  expect(tab.status.current().stuck).toBeNull();
});

it("저장은 됐는데 답만 받지 못했으면 어느 탭이 이어 보내도 두 번 더하지 않는다", async () => {
  for (const sender of ["바꾼 탭", "바꾼 탭이 닫힘", "다른 탭"]) {
    server = createServer();
    server.set("holdings", [own(10)]);
    localStorage.clear();
    const [a, b] = [await openTab(), await openTab()];
    await later();
    storageEvent("chartline.account"); // 다른 탭이 주인을 적은 것을 안다
    await later();
    server.lose = true;
    a.buy(5);
    if (sender === "다른 탭") await b.sync.flush();
    else await later(1_000);
    server.lose = false;
    if (sender === "바꾼 탭이 닫힘") a.stop();
    storageEvent("chartline.holdings.me");
    await later(70_000);
    expect(saved("holdings")).toEqual([own(15)]);
    expect([a.quantity(), b.quantity()]).toEqual([15, 15]);
    expect([a, b].flatMap((tab) => tab.status.current().notices)).toEqual([]);
    a.stop();
    b.stop();
  }
});

it("브라우저에 저장하지 못한 변경도 계정에 한 번만 저장하고, 다른 탭의 새 값을 덮지 않는다", async () => {
  const [a, b] = [await openTab(), await openTab()];
  await later();
  const unblock = blockStorage();
  a.buy(5);
  await later();
  expect(saved("holdings")).toEqual([own(15)]);
  expect(a.holdings.current()).toEqual({ value: [own(15)], saved: false });
  unblock();
  b.notes.update(() => ({ B: "다른 탭" }));
  comeBack();
  await later();
  b.buy(1);
  await later();
  comeBack();
  await later();
  expect(saved("holdings")).toEqual([own(16)]);
  expect(a.holdings.current()).toEqual({ value: [own(16)], saved: true });
  expect(b.quantity()).toBe(16);
  expect(saved("notes")).toEqual({ B: "다른 탭" });
});

it("저장하지 못하는 동안 다른 탭이 저장한 것과 합친다", async () => {
  const [a, b] = [await openTab(), await openTab()];
  await later();
  server.fail = 503;
  const unblock = blockStorage();
  a.notes.update((all) => ({ ...all, A: "a" }));
  unblock();
  b.notes.update((all) => ({ ...all, B: "b" }));
  server.fail = undefined;
  comeBack();
  await later(70_000);
  expect(saved("notes")).toEqual({ A: "a", B: "b" });
  expect(a.notes.current()).toEqual({ value: { A: "a", B: "b" }, saved: true });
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

it("다른 기기에서 데이터를 지웠으면 되살리지 않고, 그 뒤에 적은 것만 올린다", async () => {
  server.set("notes", { A: "지우기 전" });
  const tab = await openTab();
  await later();
  server.user = null;
  tab.notes.update((all) => ({ ...all, B: "지운 뒤" }));
  await later();
  tab.stop();
  for (const kind of KINDS) server.of("me")[kind] = { value: null, version: 0 };
  server.user = "me"; // 같은 사람은 지운 뒤에도 id 가 같다
  const again = await openTab();
  await later();
  expect(saved("notes")).toEqual({ B: "지운 뒤" });
  expect(again.holdings.current().value).toEqual([]);
  expect(saved("holdings")).toBeNull();
});

it("지우고 다시 만들어 번호가 같아도 내용이 다르면 받는다", async () => {
  const tab = await openTab();
  await later();
  server.of("me").holdings = { value: [own(7)], version: 1 };
  comeBack();
  await later();
  expect(tab.quantity()).toBe(7);
});

it("알림 표시만 바뀐 가격은 다른 기기에서 지우거나 고친 대로 따른다", async () => {
  const price = (value: number, memo: string) => ({ price: value, memo, from: 1 });
  server.set("my_prices", { A: [price(3, "목표"), price(2, "손절")] });
  const tab = await openTab();
  await later();
  tab.myPrices.update((all) => ({
    A: all.A!.map((item) => ({ ...item, alert: "open" as const })),
  }));
  tab.stop();
  server.set("my_prices", { A: [price(3, "새 목표")] });
  const again = await openTab();
  await later();
  expect(saved("my_prices")).toEqual({ A: [{ ...price(3, "새 목표"), alert: "open" }] });
  expect(again.status.current().notices).toEqual([]);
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

it("답한 뒤 실패하면 알리고 이어서 다시 하며, 취소하고 로그아웃하면 브라우저의 것을 둔다", async () => {
  localStorage.setItem("chartline.notes", JSON.stringify({ A: "브라우저" }));
  const tab = await openTab();
  await later();
  server.fail = 503;
  tab.sync.answer(true);
  await later(1_000);
  expect(tab.status.current()).toMatchObject({ asking: true, stuck: expect.any(String) });
  await tab.sync.leave(async () => {
    server.user = null;
  }, true);
  server.fail = undefined;
  await later(70_000);
  expect(tab.owner.current().value).toBeNull();
  expect(tab.notes.current().value).toEqual({ A: "브라우저" });
  expect(saved("notes")).toBeNull();
});

it("두 탭에서 함께 답했으면 진 탭의 답을 다음에 쓰지 않는다", async () => {
  localStorage.setItem("chartline.notes", JSON.stringify({ A: "브라우저" }));
  const [a, b] = [await openTab(), await openTab()];
  await later();
  a.sync.answer(true);
  b.sync.answer(false);
  await later();
  storageEvent("chartline.account");
  await later();
  expect(saved("notes")).toEqual({ A: "브라우저" });
  // 다른 탭에서 사본의 주인이 사라졌고, 그 뒤에 새로 적었다
  b.owner.update(() => null);
  localStorage.setItem("chartline.notes", JSON.stringify({ B: "새로" }));
  storageEvent("chartline.account");
  await later();
  expect(b.status.current().asking).toBe(true);
  expect(b.notes.current().value).toEqual({ B: "새로" });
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
  expect(Object.keys(localStorage).filter((key) => key.endsWith(".other"))).toEqual([]);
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
  storageEvent("chartline.holdings.me");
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
  }, true);
  await later();
  expect({ ...localStorage }).toEqual({ "chartline.theme": '"dark"', "chartline.account": "null" });

  server.user = "me"; // 쿠키가 남아 있던 경우
  storageEvent("chartline.holdings.me");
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
  await expect(tab.sync.leave(() => Promise.reject(new Error("실패")), true)).rejects.toThrow();
  expect(tab.quantity()).toBe(11);
  server.fail = undefined;
  await later(70_000);
  expect(saved("holdings")).toEqual([own(11)]);
});

it("로그아웃하는 동안 다른 탭에서 적은 것은 다시 로그인할 때 저장한다", async () => {
  const [a, b] = [await openTab(), await openTab()];
  await later();
  await a.sync.leave(async () => {
    b.notes.update(() => ({ A: "그사이" }));
    server.user = null;
  }, true);
  expect(b.notes.current().value).toEqual({});
  await later();
  a.stop();
  b.stop();
  server.user = "me";
  await openTab();
  await later();
  expect(saved("notes")).toEqual({ A: "그사이" });
});

it("맞추고 있을 때만 그렇다고 한다", async () => {
  const tab = await openTab();
  expect(tab.status.current().syncing).toBeNull();
  await later();
  expect(tab.status.current().syncing).toBe(true);
  server.fail = 0;
  comeBack();
  await later(1_000);
  expect(tab.status.current().syncing).toBe(false);
  server.fail = undefined;
  await later(70_000);
  expect(tab.status.current().syncing).toBe(true);
});

it("브라우저에 쓰지 못한 탭의 것은 다른 사람이 로그인해도 그 계정으로 가지 않고, 주인이 돌아오면 저장한다", async () => {
  const tab = await openTab();
  await later();
  const unblock = blockStorage();
  server.fail = 0;
  tab.notes.update(() => ({ A: "내 것" }));
  await later(100);
  unblock();
  server.fail = undefined;
  server.user = "other";
  await openTab();
  await later();
  tab.signIn("other");
  await later();
  expect(saved("notes", "other")).toBeNull();
  expect(tab.notes.current()).toEqual({ value: {}, saved: true });

  server.user = "me";
  await openTab();
  await later();
  expect(saved("notes")).toEqual({ A: "내 것" });
});

it("브라우저에 쓰지 못했던 탭이 다시 로그인해도 다른 기기의 것을 지우지 않는다", async () => {
  const tab = await openTab();
  await later();
  const unblock = blockStorage();
  tab.notes.update(() => ({ A: "이 기기" }));
  await later();
  unblock();
  server.user = null;
  await later(100);
  tab.stop();
  server.set("notes", { A: "이 기기", B: "다른 기기" });
  server.user = "me";
  await openTab();
  await later();
  tab.signIn("me");
  await later();
  expect(saved("notes")).toEqual({ A: "이 기기", B: "다른 기기" });
  expect(tab.notes.current().value).toEqual({ A: "이 기기", B: "다른 기기" });
});

it("브라우저에 쓰지 못하는 동안에도 탭끼리 같은 것을 고치고, 새로 연 탭도 이어받는다", async () => {
  const [a, b] = [await openTab(), await openTab()];
  await later();
  server.fail = 503;
  a.notes.update(() => ({ A: "처음" }));
  const unblock = blockStorage();
  b.notes.update((all) => ({ ...all, B: "b" }));
  a.notes.update(({ B }) => ({ B: B! }));
  const c = await openTab();
  expect(c.notes.current()).toEqual({ value: { B: "b" }, saved: false });
  server.fail = undefined;
  await later(70_000);
  expect(saved("notes")).toEqual({ B: "b" });
  unblock();
  comeBack();
  await later();
  expect(localStorage.getItem("chartline.notes.me")).toContain('"B":"b"');
  expect(a.notes.current()).toEqual({ value: { B: "b" }, saved: true });
});

it("답을 받지 못한 것을 되돌려도, 새로 고치거나 다른 기기가 그 위에 덧써도 되살아나지 않는다", async () => {
  for (const reload of [false, true]) {
    localStorage.clear();
    server = createServer();
    server.set("notes", { A: "a" });
    let tab = await openTab();
    await later();
    server.lose = true;
    tab.notes.update(() => ({ A: "고침", B: "b" }));
    await later(900);
    server.lose = false;
    server.set("notes", { A: "고침", B: "b", C: "다른 기기" });
    tab.notes.update(() => ({ A: "a" }));
    expect(tab.status.current().stuck).not.toBeNull();
    if (reload) {
      tab.stop();
      tab = await openTab();
    }
    await later(70_000);
    expect(saved("notes")).toEqual({ A: "a", C: "다른 기기" });
    expect(tab.notes.current().value).toEqual({ A: "a", C: "다른 기기" });
    expect(tab.status.current().notices).toEqual([]);
    tab.stop();
  }
});

it("답을 받지 못했으면 되돌려 base 와 같아져도 보내지 못한 것으로 센다", async () => {
  const tab = await openTab();
  await later();
  server.lose = true;
  tab.notes.update(() => ({ A: "a" }));
  await later(900);
  server.fail = 503;
  tab.notes.update(() => ({}));
  expect(await tab.sync.flush()).toBe(false);
  expect(tab.status.current().stuck).toContain("아직 저장하지 못한");
});

it("물러난 사람의 것을 브라우저에 두지 못했으면 두었다고 하지 않고, 쓸 수 있게 되면 둔다", async () => {
  for (const how of ["다른 사람", "로그아웃"]) {
    localStorage.clear();
    server = createServer();
    const tab = await openTab();
    await later();
    const unblock = blockStorage();
    server.fail = 0;
    tab.notes.update(() => ({ A: "내 것" }));
    await later(100);
    server.fail = undefined;
    if (how === "로그아웃") await tab.sync.leave(async () => {}, true);
    server.user = "other";
    tab.signIn("other");
    await later();
    const notices = () =>
      tab.status
        .current()
        .notices.map(({ text }) => text)
        .join();
    expect(notices()).toContain("이 탭을 닫으면 사라집니다");
    expect(notices()).not.toContain("따로 두었습니다");
    expect(tab.notes.current().value).toEqual({});
    unblock();
    comeBack();
    await later();
    expect(notices()).toContain("따로 두었습니다");
    expect(localStorage.getItem("chartline.notes.me")).toContain("내 것");
    expect(saved("notes", "other")).toBeNull();
    stops.forEach((stop) => stop());
    server.user = "me";
  }
});

it("합친 것을 브라우저에 쓰지 못했으면 로그인 전에 적은 것을 지우지 않는다", async () => {
  localStorage.setItem("chartline.notes", JSON.stringify({ A: "브라우저" }));
  const tab = await openTab();
  await later();
  const unblock = blockStorage();
  tab.sync.answer(true);
  await later(10);
  unblock();
  expect(localStorage.getItem("chartline.notes")).toContain("브라우저");
});

it("잠금이 없는 브라우저에서 늦게 온 답이 더 나중 것을 되돌리지 않는다", async () => {
  Object.defineProperty(navigator, "locks", { configurable: true, value: undefined });
  server.set("notes", { A: "처음" });
  const b = await openTab();
  await later();
  let release = () => {};
  server.late = new Promise((resolve) => (release = resolve));
  const a = await openTab();
  await later(100);
  server.late = undefined;
  b.notes.update(() => ({ A: "나중" }));
  await later();
  expect(saved("notes")).toEqual({ A: "나중" });
  release();
  await later();
  expect(a.notes.current().value).toEqual({ A: "나중" });
  expect(saved("notes")).toEqual({ A: "나중" });
  expect([a, b].flatMap((tab) => tab.status.current().notices)).toEqual([]);
});

it.each([
  ["저장한 적이 있으면", { A: "처음" }],
  ["처음 저장하는 것이면", undefined],
])(
  "잠금이 없는 브라우저에서 로그아웃한 뒤 온 답이 치운 사본을 다시 만들지 않는다: %s",
  async (_, before) => {
    Object.defineProperty(navigator, "locks", { configurable: true, value: undefined });
    if (before) server.set("notes", before);
    const [a, b] = [await openTab(), await openTab()];
    await later();
    let release = () => {};
    server.hold = new Promise((resolve) => (release = resolve));
    a.notes.update(() => ({ A: "나중" }));
    await later(1_000);
    await b.sync.leave(async () => {}, false);
    release();
    await later(100);
    expect(Object.keys(localStorage)).toEqual(["chartline.account"]);
    expect(saved("notes")).toEqual({ A: "나중" });
  },
);

it("무작위: 끊기고, 답을 잃고, 브라우저에 쓰지 못하고, 사람이 바뀌어도 적은 것이 남고 섞이지 않는다", async () => {
  const random = (seed: number) => () => (seed = (seed * 48271) % 2147483647) / 2147483647;
  for (let seed = 1; seed <= 12; seed++) {
    const next = random(seed * 7919);
    const pick = (count: number) => Math.floor(next() * count);
    const log: string[] = [];
    localStorage.clear();
    server = createServer();
    let tabs = [await openTab(), await openTab()];
    await later();
    let unblock: (() => void) | undefined;
    /** 사람마다 마지막으로 적은 것. 탭마다 다른 종목만 고치므로 부딪힐 일이 없다 */
    const wrote: Record<string, Record<string, string>> = { me: {}, other: {} };
    const recover = async () => {
      unblock?.();
      unblock = undefined;
      server.fail = undefined;
      server.lose = false;
      await later(70_000);
      for (const kind of KINDS) for (const { owner } of tabs) storageEvent(`${kind}.${owner}`);
      comeBack();
      await later();
    };
    for (let step = 0; step < 25; step++) {
      const [turn, which] = [pick(12), pick(2)];
      const tab = tabs[which]!;
      const user = tab.owner.current().value!;
      const code = `${user.toUpperCase()}${which}${pick(2)}`;
      log.push(`${turn}/${which}/${code}`);
      if (turn < 5) {
        const text = turn < 2 ? "" : `${step}`;
        tab.notes.update((all) => parseNotes({ ...all, [code]: text }));
        if (text) wrote[user]![code] = text;
        else delete wrote[user]![code];
      } else if (turn < 7) await later([30, 900, 4_000, 9_000][pick(4)]);
      else if (turn === 7) server.fail = server.fail === undefined ? [0, 503][pick(2)] : undefined;
      else if (turn === 8) server.lose = !server.lose;
      else if (turn === 9) {
        if (unblock) unblock();
        unblock = unblock ? undefined : blockStorage();
      } else if (turn === 10) {
        tab.stop();
        tabs[which] = await openTab();
      } else {
        if (unblock) await recover(); // 쓰지 못한 채 모든 탭을 닫으면 사라진다
        stops.forEach((stop) => stop());
        server.user = server.user === "me" ? "other" : "me";
        server.fail = undefined;
        tabs = [await openTab(), await openTab()];
        await later();
      }
      await later(2);
    }
    await recover();
    for (const user of ["me", "other", "me"]) {
      stops.forEach((stop) => stop());
      server.user = user;
      tabs = [await openTab(), await openTab()];
      await later(70_000);
      const why = `seed ${seed} ${user}: ${log.join(" ")}`;
      expect(saved("notes", user) ?? {}, why).toEqual(wrote[user]);
      for (const { notes } of tabs) expect(notes.current().value, why).toEqual(wrote[user]);
    }
    stops.forEach((stop) => stop());
    stops = [];
  }
}, 30_000);
