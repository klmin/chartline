import type { PriceLine } from "@/lib/price-lines";

/** 매물대 가로 막대 하나(ADR 0019). length 는 가장 긴 막대를 1 로 한 길이다 */
export type VolumeBar = {
  low: number;
  high: number;
  length: number;
  /** 최다 거래 칸, 거래의 70% 가 모인 구간, 나머지 */
  zone: "poc" | "area" | "rest";
};

/** 매물대 선의 근거에서 막대를 만든다. 매물대가 없으면 빈 목록 */
export function volumeBars(lines: readonly PriceLine[]): VolumeBar[] {
  const prices = new Map(lines.flatMap((l) => (l.profile ? [[l.profile.level, l.price]] : [])));
  const [poc, top, bottom] = [prices.get("POC"), prices.get("VAH"), prices.get("VAL")];
  const profile = lines.find((l) => l.profile)?.profile;
  if (!profile || poc == null || top == null || bottom == null) return [];

  const { low, high, shares } = profile;
  const width = (high - low) / shares.length;
  const longest = Math.max(...shares);
  // 선과 막대가 어긋나지 않게 선 가격으로 칸을 정한다. 경계끼리 견주면 소수 오차로 한 칸씩 밀려 가운데 가격을 쓴다
  const pocIndex = Math.round((poc - low) / width - 0.5);
  return shares.map((share, i) => {
    const middle = low + (i + 0.5) * width;
    const inArea = bottom < middle && middle < top;
    return {
      low: low + i * width,
      high: low + (i + 1) * width,
      length: share / longest,
      zone: i === pocIndex ? "poc" : inArea ? "area" : "rest",
    };
  });
}

export type BarRect = Pick<VolumeBar, "zone"> & {
  x: number;
  y: number;
  width: number;
  height: number;
};

/**
 * 막대를 그릴 사각형(픽셀). 오른쪽 끝에 붙고 가장 긴 막대가 maxWidth 다. bottom 아래는 자른다.
 * 이웃 칸은 같은 경계를 반올림해 써서 겹치지 않는다. 칸이 1픽셀보다 얇아 같은 줄에 놓이면 최다 거래 칸, 긴 칸 순으로 하나만 남긴다
 */
export function barRects(
  bars: readonly VolumeBar[],
  toY: (price: number) => number | null,
  { right, bottom, maxWidth }: { right: number; bottom: number; maxWidth: number },
): BarRect[] {
  const rows = new Map<number, BarRect>(); // 맨 윗줄 → 막대
  for (const { low, high, length, zone } of bars) {
    const [y0, y1] = [toY(high), toY(low)];
    if (y0 === null || y1 === null) continue;
    const y = Math.round(y0);
    const height = Math.min(Math.max(Math.round(y1), y + 1), Math.round(bottom)) - y;
    const width = Math.round(length * maxWidth);
    if (height <= 0 || width <= 0) continue;
    const other = rows.get(y);
    if (other && zone !== "poc" && other.width >= width) continue; // 최다 거래 칸보다 긴 칸은 없다
    rows.set(y, { x: right - width, y, width, height, zone });
  }
  return [...rows.values()];
}

/** 0.0412 → 가장 긴 막대가 뜻하는 비율. 매물대가 없으면 null */
export function longestShare(line: PriceLine | undefined): number | null {
  return line?.profile ? Math.max(...line.profile.shares) : null;
}
