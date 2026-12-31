import { describe, expect, it } from "vitest";

import {
  basisNotes,
  pricePrecision,
  byPriceDesc,
  changedParams,
  DEFAULT_LINE_TOGGLES,
  formatPercent,
  formatPrice,
  formulaText,
  lineQuery,
  lineTitle,
  paramsText,
  priceRangeWith,
  type PriceLine,
  requestedRef,
} from "./price-lines";

const line = (price: number, kind: PriceLine["kind"], touches = 2): PriceLine => ({
  price,
  kind,
  touches,
  first_touch: "2026-01-02",
  last_touch: "2026-02-02",
  valid_from: "2026-01-09",
  as_of: "2026-12-14",
  close: 100,
  buy: null,
  entry: null,
  loss_rate: null,
  gain_rate: null,
  quantity_per_loss: null,
  swing: null,
  pivot: null,
  profile: null,
  formula: { name: "support_resistance", version: 1, params: { left: 5, tol: 0.5 } },
});

describe("price-lines", () => {
  it("저장한 그림의 근거는 계산식마다 기간·파라미터를 한 줄로 적고 참고값이라고 적는다", () => {
    const formula = (name: string) => ({ name, version: 1, params: { bins: 24 } });
    const profile = { start_date: "2026-01-05" } as PriceLine["profile"];
    const pivot = { start_date: "2026-12-07", end_date: "2026-12-11" } as PriceLine["pivot"];
    const lines = [
      { ...line(3, "volume_profile"), profile, formula: formula("volume_profile") },
      { ...line(2, "pivot_point"), pivot, formula: formula("pivot_week") },
      line(1, "support"),
      line(4, "resistance"),
    ];
    expect(basisNotes(lines)).toEqual([
      "지지·저항: 2026-12-14 종가까지 · support_resistance v1 · left 5 · tol 0.5",
      "피벗(주): 2026-12-07 ~ 2026-12-11 · pivot_week v1 · bins 24",
      "매물대: 2026-01-05 ~ 2026-12-14 · volume_profile v1 · bins 24",
      "금액선은 규칙으로 계산한 참고값이며 매매 신호가 아닙니다.",
    ]);
    expect(basisNotes([])).toEqual([]);
  });

  it("제목은 종류와 반응 횟수", () => {
    expect(lineTitle(line(1, "support", 4))).toBe("지지 4회");
    expect(lineTitle(line(1, "resistance"))).toBe("저항 2회");
  });

  it("매수는 차수, 손절은 이름만", () => {
    const step = { step: 2, weight: 0.5, average_price: 1, source: "atr" as const };
    expect(lineTitle({ ...line(1, "buy"), touches: null, buy: step })).toBe("2차 매수");
    expect(lineTitle({ ...line(1, "stop"), touches: null, loss_rate: 0.1 })).toBe("손절");
  });

  it("되돌림은 비율", () => {
    const title = (ratio: number) => {
      const swing = {
        ratio,
        start_date: "2026-01-02",
        start_price: 1,
        end_date: "2026-02-02",
        end_price: 2,
        truncated: false,
      };
      return lineTitle({ ...line(1, "fibonacci"), touches: null, swing });
    };
    expect([0, 0.236, 0.5, 1].map(title)).toEqual([
      "되돌림 0%",
      "되돌림 23.6%",
      "되돌림 50%",
      "되돌림 100%",
    ]);
  });

  it("피벗 포인트는 기간과 단계", () => {
    const title = (name: string) =>
      lineTitle({
        ...line(1, "pivot_point"),
        touches: null,
        formula: { name, version: 1, params: {} },
        pivot: {
          level: "R1",
          start_date: "2026-12-07",
          end_date: "2026-12-11",
          bars: 5,
          high: 3,
          low: 1,
          close: 2,
        },
      });
    expect(["pivot_week", "pivot_month"].map(title)).toEqual(["주 R1", "월 R1"]);
  });

  it("매물대는 단계별 이름", () => {
    const title = (level: "VAH" | "POC" | "VAL") =>
      lineTitle({
        ...line(1, "volume_profile"),
        touches: null,
        profile: {
          level,
          start_date: "2026-06-30",
          value_area_share: 0.71,
          low: 0,
          high: 2,
          shares: [1],
        },
      });
    expect((["VAH", "POC", "VAL"] as const).map(title)).toEqual([
      "매물대 상단",
      "최다 거래",
      "매물대 하단",
    ]);
  });

  it("눌림목은 이름을 앞에 붙여 분할매수와 구분한다", () => {
    const formula = { name: "pullback", version: 1, params: {} };
    const title = (kind: PriceLine["kind"]) =>
      lineTitle({ ...line(1, kind), touches: null, formula });
    expect((["buy", "stop", "target"] as const).map(title)).toEqual([
      "눌림목 매수",
      "눌림목 손절",
      "눌림목 목표",
    ]);
  });

  it("켠 묶음만 쿼리로", () => {
    expect(lineQuery(DEFAULT_LINE_TOGGLES)).toEqual({});
    expect(lineQuery({ ...DEFAULT_LINE_TOGGLES, buy: true })).toEqual({ buy: "true" });
    expect(
      Object.keys(
        lineQuery({
          oversold: true,
          breakout: true,
          pullback: true,
          vp: true,
          pivot_month: true,
          pivot_week: true,
          fib: true,
          buy: true,
          sr: true,
        }),
      ),
    ).toEqual([
      "sr",
      "fib",
      "pivot_week",
      "pivot_month",
      "vp",
      "buy",
      "pullback",
      "breakout",
      "oversold",
    ]);
  });

  it("비율", () => {
    expect(formatPercent(0.0512)).toBe("5.1%");
    expect(formatPercent(-0.024)).toBe("-2.4%");
  });

  it("높은 가격부터, 원본은 그대로", () => {
    const lines = [line(1, "support"), line(3, "resistance"), line(2, "support")];
    expect(byPriceDesc(lines).map((l) => l.price)).toEqual([3, 2, 1]);
    expect(lines.map((l) => l.price)).toEqual([1, 3, 2]);
  });

  it("계산 근거 문장", () => {
    expect(formulaText(line(1, "support").formula)).toBe(
      "support_resistance v1 · left 5 · tol 0.5",
    );
  });

  it("가격 자릿수", () => {
    expect(formatPrice(72500.4, 0)).toBe("72,500");
    expect(formatPrice(182.5, 2)).toBe("182.50");
    expect(formatPrice(-1234.5, 2)).toBe("-1,234.50");
    expect(formatPrice(-0.3, 0)).toBe("0");
  });

  it("가격축 범위는 화면 밖 선까지 넓힌다", () => {
    const range = { minValue: 100, maxValue: 120 };
    expect(priceRangeWith(range, [line(90, "support"), line(110, "resistance")])).toEqual({
      minValue: 90,
      maxValue: 120,
    });
    expect(priceRangeWith(range, [])).toEqual(range);
  });

  it("계산식 기본값과 바꾼 값으로 근거를 만든다", () => {
    const formula = {
      name: "support_resistance",
      version: 1,
      title: "지지선·저항선",
      params: [{ name: "left", default: 5, min: 2, max: 20, description: "", integer: true }],
    };
    expect(formulaText(requestedRef(formula))).toBe("support_resistance v1 · left 5");
    expect(formulaText(requestedRef(formula, { left: 7 }))).toBe("support_resistance v1 · left 7");
  });

  it("기본값과 다른 값만 계산식 순서로 남긴다", () => {
    const spec = { min: 0, max: 9, description: "", integer: false };
    const formula = {
      name: "split_buy",
      version: 1,
      title: "",
      params: [
        { ...spec, name: "steps", default: 3 },
        { ...spec, name: "gap", default: 1 },
        { ...spec, name: "ramp", default: 0 },
      ],
    };
    const changed = changedParams(formula, { ramp: "0.50", gap: "1.0", steps: 4 });
    expect(Object.entries(changed)).toEqual([
      ["steps", 4],
      ["ramp", 0.5],
    ]);
    expect(changedParams(formula, { steps: "3" })).toEqual({});
    expect(paramsText(changed)).toBe("steps 4 · ramp 0.5");
  });

  it("바꾼 파라미터는 켠 묶음만 보낸다", () => {
    const params = { buy: { steps: 4, gap: 1.5 }, fib: { lookback: 60 }, sr: {} };
    expect(lineQuery({ ...DEFAULT_LINE_TOGGLES, sr: true, buy: true }, params)).toEqual({
      sr: "true",
      buy: "true",
      buy_params: "steps:4,gap:1.5",
    });
  });
});

describe("pricePrecision", () => {
  it.each([
    ["005930.KS", 183_700, 0],
    ["AAPL", 0.5, 2],
    ["BTC-USD", 49_748, 2],
    ["XRP-USD", 1.392, 3],
    ["XRP-USD", 0.8062, 4],
    ["SHIB-USD", 0.000003, 6],
    ["XRP-USD", undefined, 2],
    ["EURUSD=X", 1.0565, 4],
    ["JPYKRW=X", 814.1, 2],
    ["KRW=X", 1328.79, 2],
  ])("%s %d → 소수 %d자리", (code, price, digits) => {
    expect(pricePrecision(code, price)).toBe(digits);
  });
});
