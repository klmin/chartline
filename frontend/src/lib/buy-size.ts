import type { PriceLine } from "@/lib/price-lines";
import { createStoredValue } from "@/lib/stored-value";
import { isCoin } from "@/lib/symbol-name";

/** 통화("원", "달러") → 손절할 때 잃어도 되는 금액. 모든 종목과 매매 방식에 함께 쓴다 */
export type LossLimits = Readonly<Record<string, number>>;

/** 화면 설정처럼 브라우저에만 두고 서버로 보내지 않는다. 로그인해도 같다(ADR 0031) */
export const lossLimits = createStoredValue("chartline.loss-limits", parseLossLimits);

function parseLossLimits(stored: unknown): LossLimits {
  return Object.fromEntries(
    Object.entries(Object(stored)).filter(
      (entry): entry is [string, number] => Number.isFinite(entry[1]) && Number(entry[1]) > 0,
    ),
  );
}

/** 0 이하나 숫자가 아니면 지운다 */
export const setLossLimit = (all: LossLimits, unit: string, limit: number): LossLimits =>
  parseLossLimits({ ...all, [unit]: limit });

export type BuySize = { line: PriceLine; quantity: number; cost: number };

/** 주식은 한 주, 코인은 소수 여덟째 자리까지 사고 그 아래는 버린다. 올리면 정한 금액보다 더 잃는다 */
function floorQuantity(code: string, quantity: number): number {
  const scale = isCoin(code) ? 1e8 : 1;
  return Math.floor(quantity * scale * (1 + 1e-12)) / scale; // 19.999999999999996 은 20 이다
}

/** 매수선마다 살 수량과 금액(높은 가격부터). 손절선이 없는 매수선은 뺀다 */
export function buySizes(lines: readonly PriceLine[], code: string, limit: number): BuySize[] {
  return lines
    .flatMap((line) => {
      if (line.quantity_per_loss === null) return [];
      const quantity = floorQuantity(code, line.quantity_per_loss * limit);
      return [{ line, quantity, cost: quantity * line.price }];
    })
    .toSorted((a, b) => b.line.price - a.line.price);
}

/** "12주", "0.00133개" */
export const quantityText = (code: string, quantity: number) =>
  quantity.toLocaleString("ko-KR", { maximumFractionDigits: 8 }) + (isCoin(code) ? "개" : "주");
