import type {
  IPrimitivePaneRenderer,
  IPrimitivePaneView,
  ISeriesPrimitive,
  Logical,
  SeriesAttachedParameter,
  Time,
} from "lightweight-charts";

import type { Candle } from "@/lib/api/chart";
import { CHART_FONT, type ChartColors } from "@/lib/chart-colors";
import { visibleExtremes } from "@/lib/visible-extremes";

const FONT_SIZE = 12;
const GAP = 4; // 봉과 글자 사이
/** 글자가 창 밖으로 나가지 않게 가격축의 위아래에 비워 둘 높이 */
export const EXTREME_ROOM = FONT_SIZE + GAP * 2;

/** 보이는 구간의 최고가 위와 최저가 아래에 가격과 현재가의 등락률을 적는다. 끌거나 확대하면 다시 고른다 */
export class ExtremesPrimitive implements ISeriesPrimitive<Time> {
  private target: SeriesAttachedParameter<Time> | null = null;
  private candles: readonly Candle[] = [];
  private readonly views: readonly IPrimitivePaneView[];

  constructor(
    private readonly colors: Pick<ChartColors, "up" | "down" | "background">,
    private readonly precision: number,
  ) {
    const renderer: IPrimitivePaneRenderer = { draw: (target) => this.draw(target) };
    this.views = [{ zOrder: () => "top", renderer: () => renderer }];
  }

  /** 봉을 함께 바꾸므로 다시 그리라고 따로 알리지 않는다 */
  setData(candles: readonly Candle[]) {
    this.candles = candles;
  }

  attached(target: SeriesAttachedParameter<Time>) {
    this.target = target;
  }

  detached() {
    this.target = null;
  }

  paneViews() {
    return this.views;
  }

  private draw(canvas: Parameters<IPrimitivePaneRenderer["draw"]>[0]) {
    if (!this.target) return;
    const { series, chart } = this.target;
    const scale = chart.timeScale();
    const range = scale.getVisibleLogicalRange();
    if (!range) return;
    canvas.useMediaCoordinateSpace(({ context, mediaSize }) => {
      context.font = `600 ${FONT_SIZE}px ${CHART_FONT}`;
      context.textAlign = "center";
      context.lineJoin = "round";
      context.lineWidth = 4;
      context.strokeStyle = this.colors.background; // 봉이나 선과 겹쳐도 읽히게 두른다
      for (const { side, index, price, text } of visibleExtremes(
        this.candles,
        range,
        this.precision,
      )) {
        const x = scale.logicalToCoordinate(index as Logical);
        const y = series.priceToCoordinate(price);
        if (x === null || y === null) continue;
        const high = side === "high";
        const half = context.measureText(text).width / 2 + GAP;
        const at = [
          Math.max(half, Math.min(x, mediaSize.width - half)),
          high
            ? Math.max(y - GAP, FONT_SIZE + GAP)
            : Math.min(y + GAP, mediaSize.height - FONT_SIZE - GAP),
        ] as const;
        context.textBaseline = high ? "bottom" : "top";
        context.fillStyle = high ? this.colors.up : this.colors.down;
        context.strokeText(text, ...at);
        context.fillText(text, ...at);
      }
    });
  }
}
