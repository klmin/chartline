import type { IPrimitivePaneRenderer, SeriesAttachedParameter, Time } from "lightweight-charts";
import { expect, it } from "vitest";

import { ExtremesPrimitive } from "./extremes-primitive";

type Target = Parameters<IPrimitivePaneRenderer["draw"]>[0];

/** 300×200 창. 글자 폭은 늘 100 */
function draw(primitive: ExtremesPrimitive) {
  const written: unknown[][] = [];
  const context = {
    fillStyle: "",
    textBaseline: "",
    measureText: () => ({ width: 100 }),
    strokeText: () => {},
    fillText: (...at: unknown[]) => written.push([context.fillStyle, context.textBaseline, ...at]),
  };
  const scope = { context, mediaSize: { width: 300, height: 200 } };
  const target = { useMediaCoordinateSpace: (paint: (s: typeof scope) => void) => paint(scope) };
  for (const view of primitive.paneViews()) view.renderer()?.draw(target as unknown as Target);
  return written;
}

it("최고가는 위에 빨강, 최저가는 아래에 파랑으로, 창을 벗어나지 않게 적는다", () => {
  const primitive = new ExtremesPrimitive({ up: "red", down: "blue", background: "white" }, 0, {
    high: new Set(),
    low: new Set(["2026-12-15"]),
  });
  expect(draw(primitive)).toEqual([]); // 붙기 전

  let range: { from: number; to: number } | null = { from: 0, to: 2 };
  primitive.attached({
    series: { priceToCoordinate: (price: number) => 200 - price },
    chart: {
      timeScale: () => ({
        options: () => ({ barSpacing: 20 }),
        getVisibleLogicalRange: () => range,
        logicalToCoordinate: (index: number) => index * 150,
      }),
    },
  } as unknown as SeriesAttachedParameter<Time>);
  const candle = (h: number, l: number) => ({ t: "2026-12-14", o: l, h, l, c: 100, v: 1 });
  primitive.setData([candle(195, 90), candle(150, 40), candle(120, 80)]);

  expect(draw(primitive)).toEqual([
    ["red", "bottom", "최고 195 (현재 -48.7%)", 54, 16], // 왼쪽과 위쪽 끝에서 안으로 당긴다
    ["blue", "top", "최저 40 (현재 +150.0%)", 150, 164],
  ]);

  // 배당락일 점이 찍힌 봉이면 점만큼 더 내려 적고, 현재가를 따로 주면 그것과 견준다
  primitive.setData([{ ...candle(195, 90), t: "2026-12-15" }], 180);
  expect(draw(primitive)[1]).toEqual(["blue", "top", "최저 90 (현재 +100.0%)", 54, 134]);

  range = null;
  expect(draw(primitive)).toEqual([]);
  primitive.detached();
  expect(draw(primitive)).toEqual([]);
});
