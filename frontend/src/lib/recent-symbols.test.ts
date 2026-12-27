import { describe, expect, it } from "vitest";

import { RECENT_MAX, visit } from "./recent-symbols";

describe("visit", () => {
  it("맨 앞에 두고, 다시 본 종목은 옮기고, 오래된 것은 버린다", () => {
    const list = Array.from({ length: RECENT_MAX }, (_, i) => ({ code: `A${i}`, name: `${i}` }));
    expect(visit(list, { code: "NEW", name: "새 종목" }).map((s) => s.code)).toEqual([
      "NEW",
      ...list.slice(0, -1).map((s) => s.code),
    ]);
    const again = visit(list, { code: "a3", name: "이름이 바뀌었다" });
    expect(again).toHaveLength(RECENT_MAX);
    expect(again[0]).toEqual({ code: "A3", name: "이름이 바뀌었다" });
  });

  it("이름을 받지 못했으면 알던 이름을 둔다", () => {
    const apple = { code: "AAPL", name: "애플" };
    expect(visit([apple], { code: "AAPL", name: "AAPL" })).toEqual([apple]);
    expect(visit([], { code: "AAPL", name: "AAPL" })).toEqual([{ code: "AAPL", name: "AAPL" }]);
  });
});
