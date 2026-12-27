import { describe, expect, it } from "vitest";

import { changeText, type OverviewQuote, priceText, timeText } from "./market-overview";

const quote = (change_rate: number | null, change: number | null = null): OverviewQuote => ({
  price: 7318.07,
  change,
  change_rate,
  at: "2026-12-23T11:05:40Z",
});

describe("시황판 표시", () => {
  it("가격 항목은 등락률", () => {
    expect(changeText("price", quote(0.00967))).toEqual({ text: "+0.97%", trend: "up" });
    expect(changeText("price", quote(-0.00423))).toEqual({ text: "-0.42%", trend: "down" });
  });

  it("금리는 등락폭을 bp 로", () => {
    expect(changeText("percent", quote(0.0002, 0.001))).toEqual({ text: "+0.1bp", trend: "up" });
    expect(changeText("percent", quote(-0.01, -0.052))).toEqual({ text: "-5.2bp", trend: "down" });
  });

  it("반올림해 0 이면 보합, 모르면 null", () => {
    expect(changeText("price", quote(0))).toEqual({ text: "0.00%", trend: "flat" });
    expect(changeText("price", quote(-0.00004))).toEqual({ text: "0.00%", trend: "flat" });
    expect(changeText("price", quote(null))).toBeNull();
    expect(changeText("percent", quote(0.01, null))).toBeNull();
  });

  it("끝자리 5 는 올린다", () => {
    expect(changeText("price", quote(-0.02975))?.text).toBe("-2.98%");
    expect(changeText("price", quote(0.02945))?.text).toBe("+2.95%");
    expect(changeText("price", quote(0.02944))?.text).toBe("+2.94%");
  });

  it("현재값", () => {
    expect(priceText("price", quote(0))).toBe("7,318.07");
    expect(priceText("percent", { ...quote(0), price: 5.011 })).toBe("5.011%");
  });

  it("기준 시각은 보는 사람의 시간대로", () => {
    expect(timeText("2026-12-23T11:05:40Z", "Asia/Seoul")).toBe("12. 23. 20:05");
    expect(timeText("2026-12-22T15:00:00Z", "Asia/Seoul")).toBe("12. 23. 00:00");
    // 날짜뿐인 값은 시간대로 옮기지 않는다
    expect(timeText("2026-12-04", "America/New_York")).toBe("12. 4. 하루 한 번");
  });
});
