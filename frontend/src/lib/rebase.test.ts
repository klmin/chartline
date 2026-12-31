import { expect, it } from "vitest";

import type { Holding } from "./holdings";
import {
  clashes,
  holdingsShape,
  notesShape,
  pricesShape,
  rebase,
  textOf,
  watchlistShape,
} from "./rebase";

const items = (codes: string) => [...codes].map((code) => ({ code, name: code }));
const codes = (list: readonly { code: string }[]) => list.map(({ code }) => code).join("");

it.each([
  ["더하고 뺀 것", "ABC", "ACX", "ABCY", "ACYX"],
  ["순서를 바꾼 것", "ABC", "CAB", "ABCY", "CABY"],
  ["순서를 바꾸고 뺀 것", "ABC", "CA", "YABC", "CAY"],
  ["바꾸지 않았으면 서버의 순서", "ABC", "ABC", "CBA", "CBA"],
])("관심종목: %s만 다른 기기의 것 위에 얹는다", (_, base, mine, theirs, result) => {
  expect(codes(rebase(watchlistShape, items(base), items(mine), items(theirs)))).toBe(result);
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
  const result = rebase(pricesShape, base, mine, theirs);
  expect(result).toEqual({ A: mine.A, B: [price(9)] });
  expect(clashes(pricesShape, base, mine, theirs, result)).toEqual({ both: [], dropped: [] });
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
  expect(result[0]).toEqual(own("A", 2));
  expect(clashes(holdingsShape, base, mine, theirs, result)).toEqual({ both: ["A"], dropped: [] });

  const full = [...theirs, own("LAST", 1)];
  const cut = rebase(holdingsShape, base, mine, full);
  expect(clashes(holdingsShape, base, mine, full, cut).dropped).toEqual(["NEW"]);
});
