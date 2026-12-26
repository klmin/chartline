import type {
  IPrimitivePaneRenderer,
  IPrimitivePaneView,
  ISeriesPrimitive,
  SeriesAttachedParameter,
  Time,
} from "lightweight-charts";

import { barRects, type VolumeBar } from "@/lib/volume-bars";

const MAX_WIDTH = 0.25; // 창 폭 대비 가장 긴 막대
const GAP_FROM = 4; // 이보다 높은 막대는 사이를 1픽셀 띄운다
/** 매물대 선과 같은 색(#rrggbb)에 붙이는 농도: 75%, 38%, 18% */
const ALPHA: Record<VolumeBar["zone"], string> = { poc: "bf", area: "61", rest: "2e" };

/** 가격 창 오른쪽 끝에 봉과 선 뒤로 그리는 매물대 막대(ADR 0019). 창의 bottom(0~1) 아래에는 그리지 않는다 */
export class VolumeBarsPrimitive implements ISeriesPrimitive<Time> {
  private series: SeriesAttachedParameter<Time>["series"] | null = null;
  private readonly views: readonly IPrimitivePaneView[];

  constructor(
    private readonly bars: readonly VolumeBar[],
    private readonly bottom: number,
    private readonly color: string,
  ) {
    const renderer: IPrimitivePaneRenderer = { draw: (target) => this.draw(target) };
    this.views = [{ zOrder: () => "bottom", renderer: () => renderer }];
  }

  attached({ series }: SeriesAttachedParameter<Time>) {
    this.series = series;
  }

  detached() {
    this.series = null;
  }

  paneViews() {
    return this.views;
  }

  private draw(target: Parameters<IPrimitivePaneRenderer["draw"]>[0]) {
    const { series } = this;
    if (!series) return;
    target.useBitmapCoordinateSpace(({ context, bitmapSize, verticalPixelRatio }) => {
      const toY = (price: number) => {
        const y = series.priceToCoordinate(price);
        return y === null ? null : y * verticalPixelRatio;
      };
      const area = {
        right: bitmapSize.width,
        bottom: bitmapSize.height * this.bottom,
        maxWidth: bitmapSize.width * MAX_WIDTH,
      };
      for (const rect of barRects(this.bars, toY, area)) {
        const gap =
          rect.height >= GAP_FROM * verticalPixelRatio ? Math.round(verticalPixelRatio) : 0;
        context.fillStyle = this.color + ALPHA[rect.zone];
        context.fillRect(rect.x, rect.y, rect.width, rect.height - gap);
      }
    });
  }
}
