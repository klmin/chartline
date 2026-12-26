import type {
  IPriceLine,
  ISeriesPrimitive,
  SeriesAttachedParameter,
  Time,
} from "lightweight-charts";

import { labeledLines } from "@/lib/line-labels";
import type { PriceLine } from "@/lib/price-lines";

/** 겹치는 금액선 이름표를 감춘다(선은 그대로). 확대·이동·크기 변경으로 좌표가 바뀔 때마다 다시 고른다 */
export class LineLabelsPrimitive implements ISeriesPrimitive<Time> {
  private series: SeriesAttachedParameter<Time>["series"] | null = null;
  private readonly hidden = new Set<PriceLine>();

  constructor(
    private readonly drawn: ReadonlyMap<PriceLine, IPriceLine>,
    private readonly close: number,
  ) {}

  attached({ series }: SeriesAttachedParameter<Time>) {
    this.series = series;
  }

  detached() {
    this.series = null;
  }

  updateAllViews() {
    const { series } = this;
    if (!series) return;
    const labeled = labeledLines([...this.drawn.keys()], this.close, (price) =>
      series.priceToCoordinate(price),
    );
    // 바뀐 것만 고친다 — 고칠 때마다 차트를 다시 그린다
    for (const [line, priceLine] of this.drawn) {
      const visible = labeled.has(line);
      if (visible !== this.hidden.has(line)) continue;
      if (visible) this.hidden.delete(line);
      else this.hidden.add(line);
      priceLine.applyOptions({ axisLabelVisible: visible });
    }
  }
}
