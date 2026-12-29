import { describe, expect, it } from "vitest";

import type { Backup } from "./backup";
import {
  addDays,
  daysBetween,
  digestOf,
  exportedOn,
  isDue,
  later,
  parseBackupState,
  started,
} from "./backup-reminder";

const EMPTY: Backup = { watchlist: [], prices: {}, holdings: [], notes: {}, sales: [] };
const some: Backup = {
  ...EMPTY,
  watchlist: [
    { code: "A", name: "A" },
    { code: "B", name: "B" },
  ],
  prices: { A: [{ price: 10, memo: "목표", from: 5 }] },
  notes: { A: "이유" },
};
const changed = { ...some, notes: { A: "다른 이유" } };

describe("backup-reminder", () => {
  it("내보낸 적이 없으면 처음 본 날부터 7일 뒤에 알린다", () => {
    const state = started("2026-12-29");
    expect(isDue(state, some, "2027-01-04")).toBe(false);
    expect(isDue(state, some, "2027-01-05")).toBe(true);
    expect(isDue(state, EMPTY, "2027-01-05")).toBe(false);
  });

  it("내보낸 뒤에는 30일이 지나고 바뀐 것이 있을 때만 알린다", () => {
    const state = exportedOn("2026-12-29", some);
    expect(isDue(state, changed, "2027-01-27")).toBe(false);
    expect(isDue(state, changed, "2027-01-28")).toBe(true);
    expect(isDue(state, some, "2027-12-31")).toBe(false);
    expect(isDue(later(state, "2027-01-28"), changed, "2027-02-03")).toBe(false);
    expect(isDue(later(state, "2027-01-28"), changed, "2027-02-04")).toBe(true);
  });

  it("순서, 이름, 알림 표시는 바뀐 것으로 보지 않는다", () => {
    const same: Backup = {
      ...some,
      watchlist: [
        { code: "B", name: "비" },
        { code: "A", name: "A" },
      ],
      prices: { A: [{ price: 10, memo: "목표", from: 5, alert: "closed" }] },
    };
    expect(digestOf(same)).toBe(digestOf(some));
    expect(digestOf({ ...some, prices: { A: [{ price: 11, memo: "목표" }] } })).not.toBe(
      digestOf(some),
    );
  });

  it("지웠다가 되돌려 순서만 달라진 것은 바뀐 것으로 보지 않는다", () => {
    const sale = (id: string) => ({
      id,
      code: "A",
      name: "A",
      date: "2026-12-29",
      quantity: 1,
      cost: 1,
      price: 2,
    });
    const own = (code: string) => ({ code, name: code, quantity: 1, price: 1 });
    const price = [{ price: 1, memo: "" }];
    const [now, moved]: Backup[] = [
      {
        ...some,
        prices: { A: price, B: price },
        holdings: [own("A"), own("B")],
        notes: { A: "a", B: "b" },
        sales: [sale("1"), sale("2")],
      },
      {
        ...some,
        prices: { B: price, A: price },
        holdings: [own("B"), own("A")],
        notes: { B: "b", A: "a" },
        sales: [sale("2"), sale("1")],
      },
    ];
    expect(digestOf(moved!)).toBe(digestOf(now!));
    expect(digestOf({ ...now!, sales: [sale("1")] })).not.toBe(digestOf(now!));
  });

  it("날을 세고, 깨진 저장값은 버린다", () => {
    expect(addDays("2027-02-26", 7)).toBe("2027-03-05");
    expect(daysBetween("2026-12-29", "2027-02-01")).toBe(34);
    const state = started("2026-12-29");
    expect(parseBackupState(state)).toEqual(state);
    for (const broken of [null, {}, { ...state, exported: "어제" }, { ...state, remindFrom: 1 }])
      expect(parseBackupState(broken)).toBeNull();
  });
});
