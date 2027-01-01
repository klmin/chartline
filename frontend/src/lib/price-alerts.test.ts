// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";

import { addPrice, myPrices, type MyPrices } from "./my-prices";
import {
  hitText,
  markHits,
  newHits,
  openHits,
  showNotification,
  takeHits,
  waitingCodes,
} from "./price-alerts";

const PRICES: MyPrices = {
  AAPL: [
    { price: 350, memo: "목표", from: 300 },
    { price: 250, memo: "", from: 300 },
  ],
  MSFT: [{ price: 500, memo: "" }], // 예전에 적어 방향을 모른다
  O: [{ price: 60, memo: "", from: 50, alert: "closed" }],
  NVDA: [{ price: 100, memo: "", from: 90 }],
};

afterEach(() => {
  localStorage.clear();
  vi.unstubAllGlobals();
});

describe("price-alerts", () => {
  it("알릴 가격이 남은 종목만, 관심종목부터 본다", () => {
    expect(waitingCodes(PRICES, [])).toEqual(["AAPL", "NVDA"]);
    expect(waitingCodes(PRICES, [{ code: "NVDA", name: "" }])).toEqual(["NVDA", "AAPL"]);
  });

  it("닿은 것만 고르고, 시세를 모르거나 이미 알렸으면 뺀다", () => {
    const current = new Map([
      ["AAPL", 351],
      ["MSFT", 501],
      ["O", 61],
    ]);
    expect(newHits(PRICES, current)).toEqual([{ code: "AAPL", item: PRICES.AAPL![0] }]);
    expect(newHits(PRICES, new Map([["AAPL", 300]]))).toEqual([]);
  });

  it("같은 가격은 한 번만 가져간다. 지웠다가 다시 적으면 새로 알린다", async () => {
    myPrices.update(() => PRICES);
    const current = new Map([["AAPL", 351]]);
    const taken = await Promise.all([takeHits(current), takeHits(current)]);
    expect(taken.map((hits) => hits.length)).toEqual([1, 0]);
    const open = openHits(myPrices.current().value);
    expect(open.map(hitText)).toEqual(["AAPL 목표 350.00 도달"]);

    myPrices.update((all) => markHits(all, open, "closed"));
    expect(openHits(myPrices.current().value)).toEqual([]);
    expect(await takeHits(current)).toEqual([]);

    myPrices.update((all) => addPrice(all, "AAPL", { price: 350, memo: "", from: 340 }));
    expect(await takeHits(current)).toHaveLength(1);
  });

  it("이름은 다른 목록에서 찾는다", () => {
    localStorage.setItem("chartline.watchlist", '[{"code":"NVDA","name":"엔비디아"}]');
    expect(hitText({ code: "NVDA", item: PRICES.NVDA![0]! })).toBe("엔비디아 내 가격 100.00 도달");
  });
});

describe("showNotification", () => {
  const hits = PRICES.AAPL!.map((item) => ({ code: "AAPL", item }));
  const stub = (permission: string, fail = false) => {
    const shown: { title: string; body: string; onclick?: () => void; close: () => void }[] = [];
    class Fake {
      static permission = permission;
      close = vi.fn();
      body: string;
      constructor(
        public title: string,
        options: { body: string },
      ) {
        if (fail) throw new TypeError("Illegal constructor");
        this.body = options.body;
        shown.push(this);
      }
    }
    vi.stubGlobal("Notification", Fake);
    return shown;
  };

  it("허락했을 때만 띄우고, 누르면 그 종목을 연다", async () => {
    const denied = stub("denied");
    await showNotification(hits, vi.fn());
    expect(denied).toEqual([]);
    const shown = stub("granted");
    const open = vi.fn();
    vi.stubGlobal("focus", vi.fn());
    await showNotification(hits.slice(0, 1), open);
    expect(shown.map(({ title }) => title)).toEqual(["AAPL 목표 350.00 도달"]);
    shown[0]!.onclick!();
    expect(open).toHaveBeenCalledWith("AAPL");
  });

  it("여러 개는 하나로 모으고, 새로 닿은 것이 없거나 띄우지 못해도 멈추지 않는다", async () => {
    const shown = stub("granted");
    await showNotification([], vi.fn());
    await showNotification(hits, vi.fn());
    expect(shown).toHaveLength(1);
    expect(shown[0]!.title).toBe("내 가격 2개 도달");
    expect(shown[0]!.body.split("\n")).toHaveLength(2);
    stub("granted", true);
    await expect(showNotification(hits, vi.fn())).resolves.toBeUndefined();
  });

  it("푸시를 켰으면 서비스 워커로, 서버와 같은 이름표로 띄운다", async () => {
    const shown = stub("granted");
    const worker = { showNotification: vi.fn() };
    vi.stubGlobal("navigator", { serviceWorker: { getRegistration: async () => worker } });
    await showNotification(hits.slice(0, 1), vi.fn());
    expect(shown).toEqual([]);
    expect(worker.showNotification).toHaveBeenCalledWith(
      "AAPL 목표 350.00 도달",
      expect.objectContaining({ tag: "AAPL 350.00 1", data: { code: "AAPL" } }), // test_prices.py 와 같은 꼴
    );
  });
});
