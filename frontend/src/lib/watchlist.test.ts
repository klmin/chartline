import { describe, expect, it } from "vitest";

import { addTo, fillName, moveIn, parseWatchlist, removeFrom, WATCHLIST_MAX } from "./watchlist";

const item = (code: string, name = code) => ({ code, name });
const many = (count: number) => Array.from({ length: count }, (_, i) => item(`S${i}`));

describe("watchlist", () => {
  it("코드는 대문자로, 중복·틀린 형식은 버린다", () => {
    const stored = [
      item("aapl", "애플"),
      item("AAPL", "나중"),
      item("A&B"),
      item(""),
      item("A".repeat(21)),
      { code: "MSFT" },
      { code: 1, name: "x" },
      null,
      "x",
      item("005930.KS", "삼성전자"),
      item("^GSPC"),
    ];
    expect(parseWatchlist(stored)).toEqual([
      item("AAPL", "애플"),
      item("005930.KS", "삼성전자"),
      item("^GSPC"),
    ]);
    for (const broken of [null, 1, "x", {}]) expect(parseWatchlist(broken)).toEqual([]);
  });

  it("40개까지만", () => {
    expect(parseWatchlist(many(50))).toEqual(many(WATCHLIST_MAX));
    expect(addTo(many(WATCHLIST_MAX), item("NEW"))).toEqual(many(WATCHLIST_MAX));
  });

  it("한 자리씩 옮기고 끝에서는 그대로 둔다", () => {
    const codes = (list: ReturnType<typeof moveIn>) => list.map(({ code }) => code).join("");
    const list = [item("A"), item("B"), item("C")];
    expect(codes(moveIn(list, "B", -1))).toBe("BAC");
    expect(codes(moveIn(list, "B", 1))).toBe("ACB");
    expect(moveIn(list, "A", -1)).toBe(list);
    expect(moveIn(list, "C", 1)).toBe(list);
    for (const step of [-1, 1] as const) expect(moveIn(list, "없음", step)).toBe(list);
  });

  it("추가는 맨 뒤, 빼기는 그 종목만", () => {
    const list = addTo(addTo([], item("aapl", "애플")), item("MSFT"));
    expect(list).toEqual([item("AAPL", "애플"), item("MSFT")]);
    expect(addTo(list, item("AAPL", "다른 이름"))).toEqual(list);
    expect(removeFrom(list, "AAPL")).toEqual([item("MSFT")]);
  });

  it("이름은 코드로 저장된 항목만 채운다", () => {
    const list = [item("AAPL"), item("MSFT", "마이크로소프트")];
    expect(fillName(list, item("AAPL", "Apple"))).toEqual([item("AAPL", "Apple"), list[1]]);
    expect(fillName(list, item("MSFT", "Microsoft"))).toEqual(list);
  });
});
