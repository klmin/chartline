import type {
  AutoscaleInfo,
  IPrimitivePaneRenderer,
  IPrimitivePaneView,
  ISeriesPrimitive,
  Logical,
  SeriesAttachedParameter,
  Time,
} from "lightweight-charts";

import type { Ichimoku } from "@/lib/indicators";
import { cloudAreas, type CloudPoint } from "@/lib/cloud";

const FILL = "26"; // 색(#rrggbb)에 붙이는 농도 15%

type Colors = { up: string; down: string; spanA: string; spanB: string };

/**
 * 두 선행스팬 사이를 봉 뒤에 칠한다(ADR 0030). 마지막 봉까지의 선은 시리즈가 그리고, 그 뒤로 이어지는 선은 여기서 그린다 —
 * 시리즈에 넣으려면 날짜가 필요한데 앞으로의 휴장일을 모른다. 봉 번호로만 자리를 잡는다
 */
export class CloudPrimitive implements ISeriesPrimitive<Time> {
  private host: SeriesAttachedParameter<Time> | null = null;
  private a: readonly (number | null)[] = [];
  private b: readonly (number | null)[] = [];
  private last = 0;
  private readonly views: readonly IPrimitivePaneView[];

  constructor(private readonly colors: Colors) {
    const renderer: IPrimitivePaneRenderer = { draw: (target) => this.draw(target) };
    this.views = [{ zOrder: () => "bottom", renderer: () => renderer }];
  }

  /** 시리즈의 데이터를 넣기 전에 부른다. 다시 그리는 것은 시리즈가 한다 */
  setData({ span_a, span_b, ahead_a, ahead_b }: Ichimoku) {
    this.a = [...span_a, ...ahead_a];
    this.b = [...span_b, ...ahead_b];
    this.last = span_a.length - 1;
  }

  attached(host: SeriesAttachedParameter<Time>) {
    this.host = host;
  }

  detached() {
    this.host = null;
  }

  paneViews() {
    return this.views;
  }

  /** 마지막 봉이 보이면 그 뒤의 구름도 가격축 범위에 넣는다 */
  autoscaleInfo(start: Logical, end: Logical): AutoscaleInfo | null {
    const from = Math.max(0, Math.floor(start));
    const to = end >= this.last ? this.a.length : Math.ceil(end) + 1;
    const values = [...this.a.slice(from, to), ...this.b.slice(from, to)].filter((v) => v !== null);
    if (values.length === 0) return null;
    return { priceRange: { minValue: Math.min(...values), maxValue: Math.max(...values) } };
  }

  private draw(target: Parameters<IPrimitivePaneRenderer["draw"]>[0]) {
    if (!this.host) return;
    const { chart, series } = this.host;
    const time = chart.timeScale();
    const range = time.getVisibleLogicalRange();
    if (!range) return;
    const from = Math.max(0, Math.floor(range.from) - 1);
    const to = Math.min(this.a.length, Math.ceil(range.to) + 2);

    target.useBitmapCoordinateSpace(({ context, horizontalPixelRatio, verticalPixelRatio }) => {
      const toX = (i: number) =>
        (time.logicalToCoordinate(i as Logical) ?? 0) * horizontalPixelRatio;
      const toY = (value: number | null | undefined) => {
        const y = value == null ? null : series.priceToCoordinate(value);
        return y === null ? null : y * verticalPixelRatio;
      };
      const bars = Array.from({ length: Math.max(0, to - from) }, (_, k) => from + k);
      const points = bars.map((i): CloudPoint | null => {
        const [a, b] = [toY(this.a[i]), toY(this.b[i])];
        return a === null || b === null ? null : { x: toX(i), a, b };
      });
      for (const { rising, points: edge } of cloudAreas(points)) {
        context.beginPath();
        for (const { x, a } of edge) context.lineTo(x, a);
        for (const { x, b } of edge.toReversed()) context.lineTo(x, b);
        context.closePath();
        context.fillStyle = (rising ? this.colors.up : this.colors.down) + FILL;
        context.fill();
      }

      // 봉이 적으면 선행스팬 2 는 아직 없어도 1 은 있다. 선은 저마다 제 값으로 잇는다(빈 값은 앞쪽에만 있다)
      context.lineWidth = verticalPixelRatio;
      for (const [span, color] of [
        [this.a, this.colors.spanA],
        [this.b, this.colors.spanB],
      ] as const) {
        context.beginPath();
        for (const i of bars) {
          const y = i < this.last ? null : toY(span[i]);
          if (y !== null) context.lineTo(toX(i), y);
        }
        context.strokeStyle = color;
        context.stroke();
      }
    });
  }
}
