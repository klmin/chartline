import type { IPriceLine, SeriesAttachedParameter, Time } from "lightweight-charts";
import { describe, expect, it, vi } from "vitest";

import type { PriceLine } from "@/lib/price-lines";

import { LineLabelsPrimitive } from "./line-labels-primitive";

const line = (price: number) => ({ price, formula: { name: "breakout" } }) as PriceLine;

describe("LineLabelsPrimitive", () => {
  it("겹치는 이름표만 감추고, 좌표가 바뀌어 자리가 나면 다시 보인다", () => {
    const [near, far] = [{ applyOptions: vi.fn() }, { applyOptions: vi.fn() }];
    const primitive = new LineLabelsPrimitive(
      new Map([
        [line(200), near as unknown as IPriceLine],
        [line(205), far as unknown as IPriceLine],
      ]),
      100,
    );
    primitive.updateAllViews(); // 붙기 전
    let zoom = 1;
    const series = { priceToCoordinate: (price: number) => price * zoom };
    primitive.attached({ series } as unknown as SeriesAttachedParameter<Time>);

    primitive.updateAllViews();
    primitive.updateAllViews(); // 그대로면 다시 그리게 하지 않는다
    expect(far.applyOptions.mock.calls).toEqual([[{ axisLabelVisible: false }]]);

    zoom = 10;
    primitive.updateAllViews();
    expect(far.applyOptions.mock.calls.slice(1)).toEqual([[{ axisLabelVisible: true }]]);
    expect(near.applyOptions).not.toHaveBeenCalled();

    primitive.detached();
    zoom = 1;
    primitive.updateAllViews();
    expect(far.applyOptions).toHaveBeenCalledTimes(2);
  });
});
