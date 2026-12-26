import type { IPriceLine, SeriesAttachedParameter, Time } from "lightweight-charts";
import { describe, expect, it, vi } from "vitest";

import type { PriceLine } from "@/lib/price-lines";

import { LineLabelsPrimitive } from "./line-labels-primitive";

const line = (price: number) => ({ price, formula: { name: "breakout" } }) as PriceLine;

/** 200·205 두 선이 있는 높이 400 창. view 를 바꾸면 확대·이동한 것과 같다 */
function setup() {
  const [first, second] = [{ applyOptions: vi.fn() }, { applyOptions: vi.fn() }];
  const primitive = new LineLabelsPrimitive(
    new Map([
      [line(200), first as unknown as IPriceLine],
      [line(205), second as unknown as IPriceLine],
    ]),
  );
  const view = { zoom: 1, close: 100, noData: false };
  const lastValueData = vi.fn(() =>
    view.noData ? { noData: true } : { noData: false, price: view.close },
  );
  const series = {
    lastValueData,
    priceToCoordinate: (price: number) => (price - 195) * view.zoom + 100,
    getPane: () => ({ getHeight: () => 400 }),
  };
  const attach = () => primitive.attached({ series } as unknown as SeriesAttachedParameter<Time>);
  const calls = (l: typeof first) => l.applyOptions.mock.calls.map(([o]) => o.axisLabelVisible);
  return {
    primitive,
    attach,
    view,
    lastValueData,
    first: () => calls(first),
    second: () => calls(second),
  };
}

describe("LineLabelsPrimitive", () => {
  it("겹치는 이름표만 감추고, 좌표가 바뀌어 자리가 나면 다시 보인다", () => {
    const { primitive, attach, view, first, second } = setup();
    primitive.updateAllViews(); // 붙기 전
    attach();
    primitive.updateAllViews();
    primitive.updateAllViews(); // 그대로면 다시 그리게 하지 않는다
    expect(second()).toEqual([false]);

    view.zoom = 10;
    primitive.updateAllViews();
    expect(second()).toEqual([false, true]);
    expect(first()).toEqual([]);

    primitive.detached();
    view.zoom = 1;
    primitive.updateAllViews();
    expect(second()).toEqual([false, true]);
  });

  it("화면에 보이는 마지막 봉의 종가가 바뀌면 비워 둘 자리도 바뀐다", () => {
    const { primitive, attach, view, lastValueData, first, second } = setup();
    attach();
    view.zoom = 10;
    primitive.updateAllViews();
    expect([first(), second()]).toEqual([[], []]);

    view.close = 200;
    primitive.updateAllViews();
    expect([first(), second()]).toEqual([[false], []]);
    view.close = 205;
    primitive.updateAllViews();
    expect([first(), second()]).toEqual([[false, true], [false]]);
    expect(lastValueData).toHaveBeenLastCalledWith(false);

    view.noData = true; // 보이는 봉이 없으면 그대로 둔다
    primitive.updateAllViews();
    expect([first(), second()]).toEqual([[false, true], [false]]);
  });
});
