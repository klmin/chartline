import { describe, expect, it } from "vitest";

import { type Backup, backupText, merge, mergeText, parseBackup } from "./backup";
import { HOLDINGS_MAX } from "./holdings";
import { MY_PRICES_MAX } from "./my-prices";
import { WATCHLIST_MAX } from "./watchlist";

const item = (code: string, name = code) => ({ code, name });
const at = (price: number, memo = "") => ({ price, memo });
const own = (code: string, quantity = 10) => ({ code, name: code, quantity, price: 100 });
const EMPTY: Backup = { watchlist: [], prices: {}, holdings: [] };

describe("backup", () => {
  it("내보낸 글을 그대로 읽는다", () => {
    const backup = {
      watchlist: [item("AAPL", "애플")],
      prices: { AAPL: [at(300, "목표")] },
      holdings: [own("AAPL")],
    };
    expect(parseBackup(backupText(backup))).toEqual(backup);
    expect(parseBackup(backupText(EMPTY))).toEqual(EMPTY);
  });

  it("우리 파일이 아니거나 모르는 판이면 읽지 않고, 틀린 항목은 버린다", () => {
    for (const text of [
      "",
      "{",
      "null",
      "[]",
      '{"watchlist":[]}',
      '{"app":"chartline","version":2}',
    ])
      expect(parseBackup(text)).toBeNull();
    const broken = { app: "chartline", version: 1, watchlist: [1, item("a b")], my_prices: "x" };
    expect(parseBackup(JSON.stringify(broken))).toEqual(EMPTY);
  });

  it("보유 종목이 없던 예전 파일도 읽는다", () => {
    const old = { app: "chartline", version: 1, watchlist: [item("A")], my_prices: {} };
    expect(parseBackup(JSON.stringify(old))).toEqual({ ...EMPTY, watchlist: [item("A")] });
  });

  it("지금 것은 순서와 이름, 메모까지 그대로 둔다", () => {
    const now = {
      watchlist: [item("B"), item("A", "이름")],
      prices: { A: [at(1, "지금")] },
      holdings: [own("A", 1)],
    };
    const added = {
      watchlist: [item("A", "옛 이름"), item("C")],
      prices: { A: [at(2), at(1, "파일")], C: [at(3)] },
      holdings: [own("A", 9), own("C")],
    };
    expect(merge(now, added)).toEqual({
      watchlist: [item("B"), item("A", "이름"), item("C")],
      prices: { A: [at(2), at(1, "지금")], C: [at(3)] },
      holdings: [own("A", 1), own("C")],
    });
    expect(mergeText(now, added)).toBe("관심종목 1개, 내 가격 2개, 보유 종목 1개를 더했습니다.");
    expect(mergeText(merge(now, added), added)).toBe("새로 더할 것이 없습니다.");
  });

  it("자리가 모자라면 지금 것을 남기고 넣지 못한 수를 알린다", () => {
    const full: Backup = {
      watchlist: Array.from({ length: WATCHLIST_MAX }, (_, i) => item(`S${i}`)),
      prices: { A: Array.from({ length: MY_PRICES_MAX }, (_, i) => at(i + 1)) },
      holdings: Array.from({ length: HOLDINGS_MAX }, (_, i) => own(`S${i}`)),
    };
    const added = { watchlist: [item("NEW")], prices: { A: [at(99)] }, holdings: [own("NEW")] };
    expect(merge(full, added).watchlist).toEqual(full.watchlist);
    expect(merge(full, added).prices.A).not.toContainEqual(at(99));
    expect(mergeText(full, added)).toBe(
      "새로 더할 것이 없습니다. 자리가 모자라 3개는 넣지 못했습니다.",
    );
  });
});
