import type { IPrimitivePaneRenderer, Logical, SeriesAttachedParameter } from "lightweight-charts";
import { expect, it } from "vitest";

import { CloudPrimitive } from "./cloud-primitive";

type Target = Parameters<IPrimitivePaneRenderer["draw"]>[0];

const ichimoku = {
  periods: [2, 3, 4] as [number, number, number],
  displacement: 2,
  conversion: [],
  base: [],
  span_a: [null, 30, 40],
  span_b: [null, 20, 20],
  ahead_a: [50, 60],
  ahead_b: [20, 10],
};
const colors = { up: "#ff0000", down: "#0000ff", spanA: "#aa0000", spanB: "#0000aa" };

/** 봉 간격 10, 가격 p 는 y = 100 - p. 캔버스 픽셀은 2배다 */
function cloud(ichimoku: Parameters<CloudPrimitive["setData"]>[0]) {
  const primitive = new CloudPrimitive(colors);
  primitive.setData(ichimoku);
  return primitive;
}

function draw(primitive: CloudPrimitive, range = { from: 0, to: 4 }) {
  const chart = {
    timeScale: () => ({
      getVisibleLogicalRange: () => range,
      logicalToCoordinate: (i: number) => i * 10,
    }),
  };
  const series = { priceToCoordinate: (price: number) => 100 - price };
  const drawn: [string, number[][]][] = [];
  let path: number[][] = [];
  const context = {
    fillStyle: "",
    strokeStyle: "",
    lineWidth: 0,
    beginPath: () => (path = []),
    lineTo: (x: number, y: number) => path.push([x, y]),
    closePath: () => undefined,
    fill: () => drawn.push([context.fillStyle, path]),
    stroke: () => drawn.push([context.strokeStyle, path]),
  };
  const scope = { context, horizontalPixelRatio: 2, verticalPixelRatio: 2 };
  const target = { useBitmapCoordinateSpace: (paint: (s: typeof scope) => void) => paint(scope) };
  primitive.attached({ chart, series } as unknown as SeriesAttachedParameter);
  for (const view of primitive.paneViews()) view.renderer()?.draw(target as unknown as Target);
  return drawn;
}

it("마지막 봉 뒤까지 칠하고, 선은 마지막 봉부터 잇는다", () => {
  const primitive = cloud(ichimoku);
  const a = [140, 120, 100, 80].map((y, i) => [20 + i * 20, y]);
  const b = [160, 160, 160, 180].map((y, i) => [20 + i * 20, y]);
  expect(draw(primitive)).toEqual([
    ["#ff000026", [...a, ...b.toReversed()]],
    ["#aa0000", a.slice(1)],
    ["#0000aa", b.slice(1)],
  ]);
});

it("선행스팬 2 가 아직 없는 봉에서도 선행스팬 1 은 잇는다", () => {
  const young = { ...ichimoku, span_b: [null, null, null], ahead_b: [null, 10] };
  expect(draw(cloud(young)).slice(-2)).toEqual([
    [
      "#aa0000",
      [
        [40, 120],
        [60, 100],
        [80, 80],
      ],
    ],
    ["#0000aa", [[80, 180]]],
  ]);
});

it("가격축은 마지막 봉이 보일 때만 그 뒤의 구름을 넣는다", () => {
  const primitive = cloud(ichimoku);
  const range = (from: number, to: number) =>
    primitive.autoscaleInfo(from as Logical, to as Logical)?.priceRange;
  expect(range(0, 1)).toEqual({ minValue: 20, maxValue: 30 });
  expect(range(0, 2)).toEqual({ minValue: 10, maxValue: 60 });
  expect(range(0, 0)).toBeUndefined();
});
