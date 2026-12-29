import { useState } from "react";

import { buySizes, lossLimits, quantityText, setLossLimit } from "@/lib/buy-size";
import { currencyOf, moneyText } from "@/lib/holdings";
import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { lineTitle, type PriceLine } from "@/lib/price-lines";

/** 손절할 때 잃어도 되는 금액을 적으면 매수선마다 살 수량을 보인다. 수량을 낼 수 없으면 그리지 않는다 */
export function BuySize({ code, lines }: { code: string; lines: readonly PriceLine[] }) {
  const { value: limits, saved } = useStoredValue(lossLimits);
  const [draft, setDraft] = useState<string>();
  const unit = currencyOf(code)?.unit;
  if (!unit || lines.every((line) => line.quantity_per_loss === null)) return null;

  const limit = limits?.[unit] ?? 0;
  // 적는 동안에는 친 그대로("1.", "0.50") 보인다. 다른 칸이나 탭에서 바뀌면 그 값을 보인다
  const shown = draft !== undefined && Number(draft) === limit ? draft : limit || "";
  const sizes = limit > 0 ? buySizes(lines, code, limit) : [];
  const total = sizes.reduce((sum, { cost }) => sum + cost, 0);
  return (
    <section aria-label="살 수량" className="buy-size">
      <label>
        손절할 때 잃어도 되는 금액({unit})
        <input
          type="number"
          inputMode="decimal"
          min={0}
          step="any"
          value={shown}
          onChange={({ currentTarget: { value } }) => {
            setDraft(value);
            lossLimits.update((all) => setLossLimit(all, unit, Number(value)));
          }}
        />
      </label>
      {sizes.length > 0 && total === 0 && <p>한 주도 살 수 없는 금액입니다.</p>}
      {total > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">구분</th>
              <th scope="col">살 수량</th>
              <th scope="col">드는 금액</th>
            </tr>
          </thead>
          <tbody>
            {sizes.map(({ line, quantity, cost }) => (
              <tr key={lineTitle(line)}>
                <th scope="row">{lineTitle(line)}</th>
                <td>{quantityText(code, quantity)}</td>
                <td>{moneyText(code, cost)}</td>
              </tr>
            ))}
            {sizes.length > 1 && (
              <tr>
                <th scope="row">합계</th>
                <td>
                  {quantityText(
                    code,
                    sizes.reduce((sum, { quantity }) => sum + quantity, 0),
                  )}
                </td>
                <td>{moneyText(code, total)}</td>
              </tr>
            )}
          </tbody>
        </table>
      )}
      {!saved && <p role="status">브라우저에 저장하지 못했습니다. 이 탭에서만 유지됩니다.</p>}
      {total > 0 && (
        <p className="muted">
          {sizes.length > 1 && "모두 "}사서 손절가에 팔면 손실이 {moneyText(code, limit)} 이내인
          수량입니다. 가격이 손절가를 건너뛰어 내리면 더 잃을 수 있습니다. 수수료·세금은 넣지
          않았습니다.
        </p>
      )}
      {limit === 0 && (
        <p className="muted">
          적으면 살 수량을 계산합니다. 모든 매매 방식에 함께 쓰고, 지금 쓰는 브라우저나 앱에만
          저장합니다.
        </p>
      )}
    </section>
  );
}
