import type { IPrimitivePaneRenderer, SeriesAttachedParameter, Time } from "lightweight-charts";
import { describe, expect, it } from "vitest";

import { VolumeBarsPrimitive } from "./volume-bars-primitive";

type Target = Parameters<IPrimitivePaneRenderer["draw"]>[0];

/** 800×500(화면 좌표) 창. 고해상도 화면은 캔버스 픽셀이 세로 2배, 가로 3배다 */
function draw(primitive: VolumeBarsPrimitive) {
  const filled: [string, ...number[]][] = [];
  const context = {
    fillStyle: "",
    fillRect: (...rect: number[]) => filled.push([context.fillStyle, ...rect]),
  };
  const scope = {
    context,
    bitmapSize: { width: 2400, height: 1000 },
    horizontalPixelRatio: 3,
    verticalPixelRatio: 2,
  };
  const target = { useBitmapCoordinateSpace: (paint: (s: typeof scope) => void) => paint(scope) };
  for (const view of primitive.paneViews()) view.renderer()?.draw(target as unknown as Target);
  return filled;
}

describe("VolumeBarsPrimitive", () => {
  const primitive = new VolumeBarsPrimitive(
    [
      { low: 80, high: 105, length: 0.5, zone: "rest" },
      { low: 200, high: 210, length: 1, zone: "poc" },
      { low: 210, high: 211, length: 0.5, zone: "area" },
    ],
    0.8,
  );

  it("시리즈에 붙기 전에는 그리지 않는다", () => {
    expect(draw(primitive)).toEqual([]);
  });

  it("봉 뒤에, 오른쪽 끝에서 창 폭의 25% 까지, 거래량 자리 위까지만 그린다", () => {
    const series = { priceToCoordinate: (price: number) => 500 - price };
    primitive.attached({ series } as unknown as SeriesAttachedParameter<Time>);

    expect(primitive.paneViews().map((v) => v.zOrder?.())).toEqual(["bottom"]);
    expect(draw(primitive)).toEqual([
      ["rgba(130, 119, 23, 0.18)", 2100, 790, 300, 8], // 800 에서 잘리고 아래 2픽셀은 틈
      ["rgba(130, 119, 23, 0.75)", 1800, 580, 600, 18],
      ["rgba(130, 119, 23, 0.38)", 2100, 578, 300, 2], // 얇은 막대는 틈이 없다
    ]);

    primitive.detached();
    expect(draw(primitive)).toEqual([]);
  });
});
