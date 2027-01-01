import { expect, it } from "vitest";

import type { Holding } from "./holdings";
import { holdingsShape, notesShape, pricesShape, rebase, textOf, watchlistShape } from "./rebase";

const items = (codes: string) => [...codes].map((code) => ({ code, name: code }));
const codes = (list: readonly { code: string }[]) => list.map(({ code }) => code).join("");

it.each([
  ["더하고 뺀 것", "ABC", "ACX", "ABCY", "ACYX"],
  ["순서를 바꾼 것", "ABC", "CAB", "ABCY", "CABY"],
  ["순서를 바꾸고 뺀 것", "ABC", "CA", "YABC", "CAY"],
  ["새로 더해 앞으로 옮긴 것", "AB", "XAB", "ABY", "XABY"],
  ["바꾸지 않았으면 서버의 순서", "ABC", "ABC", "CBA", "CBA"],
])("관심종목: %s만 다른 기기의 것 위에 얹는다", (_, base, mine, theirs, result) => {
  expect(codes(rebase(watchlistShape, items(base), items(mine), items(theirs)).value)).toBe(result);
});

it("DB 가 객체의 키 순서를 바꿔도 같은 값이다. 목록의 순서는 값이다", () => {
  expect(textOf(notesShape, { B: "2", A: "1" })).toBe(textOf(notesShape, { A: "1", B: "2" }));
  expect(
    textOf(pricesShape, pricesShape.parse({ A: [{ memo: "", alert: "open", price: 1, from: 2 }] })),
  ).toBe(textOf(pricesShape, { A: [{ price: 1, memo: "", from: 2, alert: "open" }] }));
  expect(textOf(watchlistShape, items("AB"))).not.toBe(textOf(watchlistShape, items("BA")));
});

it("내 가격은 종목이 아니라 가격마다 합친다. 알림 표시만 다르면 알리지 않는다", () => {
  const price = (value: number, memo = "") => ({ price: value, memo });
  const base = { A: [price(2), price(1)] };
  const mine = { A: [price(3), { ...price(2), alert: "open" as const }] };
  const theirs = { A: [{ ...price(2), alert: "closed" as const }, price(1)], B: [price(9)] };
  expect(rebase(pricesShape, base, mine, theirs)).toEqual({
    value: { A: mine.A, B: [price(9)] },
    both: [],
    dropped: [],
  });
});

it("둘 다 고친 것과 자리가 없어 빠진 것을 알려 준다", () => {
  const own = (code: string, quantity: number): Holding => ({
    code,
    name: code,
    quantity,
    price: 1,
  });
  const base = [own("A", 1), own("B", 1)];
  const mine = [own("A", 2), own("NEW", 1)];
  const theirs = [
    own("A", 3),
    own("B", 1),
    ...Array.from({ length: 38 }, (_, i) => own(`T${i}`, 1)),
  ];
  const result = rebase(holdingsShape, base, mine, theirs);
  expect(result.value[0]).toEqual(own("A", 2));
  expect(result).toMatchObject({ both: ["A: 다른 기기의 값은 3주, 1달러"], dropped: [] });
  expect(rebase(holdingsShape, base, mine, [...theirs, own("LAST", 1)]).dropped).toEqual(["NEW"]);
  expect(rebase(holdingsShape, base, mine, []).both).toEqual(["A: 다른 기기에서는 지웠습니다"]);
});

it("순서를 바꾼 기기가 다른 기기에서 더한 종목을 밀어내지 않는다. 자리가 없으면 내가 더한 것이 빠진다", () => {
  const base = items("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-=^"); // 39개
  const mine = [base[1]!, base[0]!, ...base.slice(2), { code: "MINE", name: "내 것" }];
  const { value, dropped } = rebase(watchlistShape, base, mine, [...base, ...items(".")]);
  expect(value).toHaveLength(40);
  expect(codes(value)).toMatch(/^BAC.*\.$/);
  expect(dropped).toEqual(["내 것"]);
});

it("가격을 다시 적으면 어느 쪽이 적었든 그 전의 알림 표시는 따라오지 않는다", () => {
  const price = (from: number, alert?: "open") => ({
    A: [{ price: 110, memo: "", from, ...(alert && { alert }) }],
  });
  const theirs = rebase(pricesShape, price(100), price(100, "open"), price(120)).value.A![0]!;
  expect([theirs.from, theirs.alert]).toEqual([120, undefined]);
  const merged = (mine: number) =>
    rebase(pricesShape, price(100), price(mine), price(100, "open")).value.A![0]!;
  expect(merged(105)).toMatchObject({ from: 105 });
  expect(merged(105).alert).toBeUndefined();
  expect(merged(100).alert).toBe("open");
});
