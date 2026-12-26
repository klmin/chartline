import type { Backtest } from "@/lib/api/backtest";

export type Summary = NonNullable<Backtest["summary"]>;
export type Trade = Backtest["trades"][number];

const SMALL_SAMPLE = 30; // ADR 0013 6항

const REASONS: Record<NonNullable<Trade["reason"]>, string> = {
  take: "익절",
  stop: "손절",
  time: "기간 만료",
};

export function reasonText(reason: Trade["reason"]): string {
  return reason ? REASONS[reason] : "보유 중";
}

/** 부호를 붙인 수익률: 0.4838 → "+48.4%". 반올림해 0 이면 부호를 붙이지 않는다 */
export function signedPercent(ratio: number, unit = "%"): string {
  const text = Math.abs(ratio * 100).toFixed(1);
  const sign = Number(text) === 0 ? "" : ratio > 0 ? "+" : "-";
  return `${sign}${text}${unit}`;
}

/** 누적 수익률을 단순 보유와 견준 한 문장 */
export function comparisonText({ strategy, hold }: Summary): string {
  // 표에 보이는 값(0.1% 단위)끼리 뺀다 — 원래 값으로 빼면 0.1%p 어긋나 보인다
  const shown = (ratio: number) => Number((ratio * 100).toFixed(1));
  const gap = (shown(strategy.total_return) - shown(hold.total_return)) / 100;
  const text = signedPercent(gap, "%p");
  if (!/^[+-]/.test(text)) return "단순 보유와 누적 수익률이 같습니다.";
  return `단순 보유보다 누적 수익률이 ${text.slice(1)} ${gap > 0 ? "높습니다" : "낮습니다"}.`;
}

/** 0.0015 → "0.15%" */
export function costText(cost: number): string {
  return `${Number((cost * 100).toFixed(4))}%`;
}

export function rulesText({ take, max_hold, cost }: Backtest["rules"]): string {
  return [
    take !== null && `익절 평균단가 + ${take} ATR`,
    `최대 ${max_hold}봉 보유`,
    `비용 살 때와 팔 때 각각 ${costText(cost)}`,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** 최근 거래부터. 보유 중인 묶음이 맨 위다 */
export function latestFirst({ trades, open_trade }: Backtest): Trade[] {
  return [...(open_trade ? [open_trade] : []), ...trades.toReversed()];
}

/** 결과를 읽을 때 알아야 할 것(phase7-backtest.md "화면") */
export function notices({ symbol }: Backtest, summary: Summary): string[] {
  return [
    summary.trade_count === 0 && "끝난 거래가 없어 승률과 평균을 낼 수 없습니다.",
    summary.trade_count > 0 &&
      summary.trade_count < SMALL_SAMPLE &&
      `끝난 거래가 ${summary.trade_count}번뿐이라 승률과 평균은 우연일 수 있습니다.`,
    summary.ambiguous_bars > 0 &&
      `하루 안의 가격 순서를 알 수 없어 불리한 쪽으로 계산한 날이 ${summary.ambiguous_bars}일 있습니다.`,
    symbol.kind === "index" &&
      "지수는 그대로 사고팔 수 없습니다. 지수 값으로 사고팔았다고 보고 계산한 참고값입니다.",
    symbol.kind === "future" &&
      "선물은 만기마다 다음 월물로 바뀝니다. 그때 생기는 가격 차이가 수익률에 섞여 있어 실제 거래 결과와 다릅니다.",
  ].filter((text) => text !== false);
}
