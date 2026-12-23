import { describe, expect, it } from "vitest";

import type { Backtest } from "@/lib/api/backtest";

import {
  comparisonText,
  costText,
  latestFirst,
  notices,
  reasonText,
  rulesText,
  signedPercent,
  type Summary,
} from "./backtest";

const performance = (total_return: number) => ({ total_return, max_drawdown: 0.1 });
const summary = (over: Partial<Summary> = {}) =>
  ({ trade_count: 30, ambiguous_bars: 0, ...over }) as Summary;
const symbol = (kind: string) => ({ symbol: { kind } }) as Backtest;

describe("backtest", () => {
  it("수익률에 부호를 붙이고, 반올림해 0 이면 붙이지 않는다", () => {
    expect([0.4838, -0.4722, 0.0004, -0.0004, 11.8202].map((v) => signedPercent(v))).toEqual([
      "+48.4%",
      "-47.2%",
      "0.0%",
      "0.0%",
      "+1182.0%",
    ]);
  });

  it("단순 보유보다 높은지 낮은지 말한다", () => {
    const text = (a: number, b: number) =>
      comparisonText(summary({ strategy: performance(a), hold: performance(b) }));
    expect(text(0.48, 5.31)).toBe("단순 보유보다 누적 수익률이 483.0%p 낮습니다.");
    expect(text(-0.1, -0.25)).toBe("단순 보유보다 누적 수익률이 15.0%p 높습니다.");
    expect(text(0.20149, 0.98651)).toBe("단순 보유보다 누적 수익률이 78.6%p 낮습니다."); // 20.1 과 98.7
    expect(text(0.1, 0.1002)).toBe("단순 보유와 누적 수익률이 같습니다.");
  });

  it("비용은 2진 소수 오차 없이 적는다", () => {
    expect([0.0015, 0.0007, 0.00015, 0].map(costText)).toEqual(["0.15%", "0.07%", "0.015%", "0%"]);
  });

  it("쓴 규칙을 적는다", () => {
    expect(rulesText({ version: 1, take: 2, max_hold: 60, cost: 0.0015 })).toBe(
      "익절 평균단가 + 2 ATR · 최대 60봉 보유 · 비용 살 때와 팔 때 각각 0.15%",
    );
  });

  it("보유 중인 묶음을 맨 위에, 나머지는 최근 것부터", () => {
    const trade = (end_date: string) => ({ end_date }) as Backtest["trades"][number];
    const [a, b, open] = [trade("2026-01-02"), trade("2026-02-03"), trade("2026-12-22")];
    expect(latestFirst({ trades: [a, b], open_trade: open } as Backtest)).toEqual([open, b, a]);
    expect(latestFirst({ trades: [a, b], open_trade: null } as Backtest)).toEqual([b, a]);
  });

  it("사유", () => {
    expect((["take", "stop", "time", null] as const).map(reasonText)).toEqual([
      "익절",
      "손절",
      "기간 만료",
      "보유 중",
    ]);
  });

  it("표본이 적거나, 불리한 쪽으로 본 날이 있거나, 선물일 때만 알린다", () => {
    expect(notices(symbol("stock"), summary())).toEqual([]);
    expect(notices(symbol("stock"), summary({ trade_count: 29 }))).toEqual([
      expect.stringContaining("29번뿐"),
    ]);
    expect(notices(symbol("stock"), summary({ trade_count: 0 }))).toEqual([
      expect.stringContaining("끝난 거래가 없어"),
    ]);
    expect(notices(symbol("index"), summary())).toEqual([
      expect.stringContaining("그대로 사고팔 수 없습니다"),
    ]);
    expect(notices(symbol("future"), summary({ ambiguous_bars: 1 }))).toEqual([
      expect.stringContaining("1일"),
      expect.stringContaining("월물"),
    ]);
  });
});
