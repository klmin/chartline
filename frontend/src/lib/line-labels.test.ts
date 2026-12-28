import { describe, expect, it } from "vitest";

import { LABEL_HEIGHT, labeledLines } from "./line-labels";
import type { PriceLine } from "./price-lines";

const line = (price: number, name = "support_resistance") =>
  ({ price, formula: { name } }) as PriceLine;
const y = (price: number) => 1000 - price; // 1원이 1픽셀
const prices = (lines: PriceLine[], toY: (price: number) => number | null = y, height = 1000) =>
  [...labeledLines(lines, 500, toY, height)].map((l) => l.price).toSorted((a, b) => a - b);

describe("labeledLines", () => {
  it("떨어져 있으면 모두 붙이고, 이름표 높이보다 가까우면 종가에 가까운 것만 붙인다", () => {
    expect(prices([line(400), line(600), line(700)])).toEqual([400, 600, 700]);
    expect(prices([line(600 + LABEL_HEIGHT), line(600)])).toEqual([600, 617]);
    expect(prices([line(600 + LABEL_HEIGHT - 1), line(600)])).toEqual([600]);
    expect(prices([line(400 - LABEL_HEIGHT + 1), line(400)])).toEqual([400]);
  });

  it("더 멀어도 매매 방식의 선이 먼저다", () => {
    expect(prices([line(600), line(610, "breakout")])).toEqual([610]);
    expect(prices([line(610, "split_buy"), line(620, "oversold")])).toEqual([610]);
  });

  it("직접 적은 가격은 매매 방식의 선보다 먼저다", () => {
    const labeled = labeledLines([line(600, "breakout"), { price: 610 }], 500, y, 1000);
    expect([...labeled]).toEqual([{ price: 610 }]);
  });

  it("마지막 종가의 자리는 비워 둔다", () => {
    expect(prices([line(505, "pullback"), line(520)])).toEqual([520]);
  });

  it("가려진 선 때문에 다른 선을 가리지는 않는다", () => {
    expect(prices([line(600), line(612), line(624)])).toEqual([600, 624]);
  });

  it("가격이 같은 선은 하나만, 확대하면 다시 나온다", () => {
    expect(prices([line(600), line(600, "split_buy")])).toEqual([600]);
    expect(prices([line(600), line(605)], (price) => y(price) * 10, 10000)).toEqual([600, 605]);
  });

  it("창 끝에 걸친 이름표는 안쪽으로 당겨진 자리로 견준다", () => {
    // y=-7 은 8 에 그려진다. y=12 는 19 떨어져 있어도 겹치고, y=25 부터 겹치지 않는다
    expect(prices([line(1007, "breakout"), line(988)])).toEqual([1007]);
    expect(prices([line(1007, "breakout"), line(975)])).toEqual([975, 1007]);
    expect(prices([line(-7, "breakout"), line(12)])).toEqual([-7]);
    expect(prices([line(-7, "breakout"), line(25)])).toEqual([-7, 25]);
  });

  it("창 밖의 선은 자리를 차지하지 않는다", () => {
    expect(prices([line(1008, "breakout"), line(1007)])).toEqual([1007]);
    expect(prices([line(-8, "breakout"), line(-7)])).toEqual([-7]);
    // 종가가 창 밖이면 종가 이름표도 없다
    expect(prices([line(520)], (price) => price - 510)).toEqual([520]);
  });

  it("좌표를 모르는 선에는 붙이지 않는다", () => {
    expect(prices([line(600)], () => null)).toEqual([]);
  });
});
