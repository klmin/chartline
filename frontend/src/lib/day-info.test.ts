import { describe, expect, it } from "vitest";

import { turnoverText } from "./day-info";

describe("turnoverText", () => {
  it("통화 단위를 붙이고 모르는 날은 null", () => {
    const values = [2_250_000_000_000, null];
    expect(turnoverText({ currency: "KRW", values }, 0)).toBe("2.3조원");
    expect(turnoverText({ currency: "USD", values }, 0)).toBe("2.3조달러");
    expect(turnoverText({ currency: "KRW", values }, 1)).toBeNull();
  });
});
