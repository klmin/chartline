import type { FormEvent } from "react";

import { useStorageNote } from "@/lib/hooks/use-storage-note";
import {
  addPrice,
  gapText,
  isReached,
  MEMO_MAX,
  MY_PRICES_MAX,
  MIN_PRICE,
  type MyPrice,
  myPrices,
  myPriceText,
  myPriceTitle,
  removePrice,
} from "@/lib/my-prices";

import { InfoTitle } from "../info";
import { AlertSwitch } from "./alert-switch";

/** 직접 적은 가격의 목록과 입력 칸. 추가는 이 종목의 차트를 받은 뒤에만 할 수 있다(없는 종목에 남지 않게) */
export function MyPricesPanel({
  code,
  prices,
  saved,
  close,
}: {
  /** 대문자 */
  code: string;
  prices: readonly MyPrice[];
  saved: boolean;
  /** 차트의 마지막 종가 */
  close?: number;
}) {
  const note = useStorageNote();
  const full = prices.length >= MY_PRICES_MAX;
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const price = Number(form.get("price"));
    myPrices.update((all) =>
      addPrice(all, code, { price, memo: String(form.get("memo")), from: close }),
    );
    event.currentTarget.reset();
  };
  return (
    <section aria-label="내 가격선" className="card my-prices">
      <InfoTitle title="내 가격선">
        직접 적은 가격을 차트에 실선으로 그립니다. {note.kept}
        액면분할이 있으면 차트의 과거 가격은 바뀌지만 적은 가격은 그대로이니 고쳐 적으세요.
      </InfoTitle>
      {prices.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">메모</th>
              <th scope="col">가격</th>
              <th scope="col">종가에서</th>
              <td />
            </tr>
          </thead>
          <tbody>
            {prices.map((item) => {
              const price = myPriceText(item, code);
              return (
                <tr key={item.price}>
                  <th scope="row">{myPriceTitle(item)}</th>
                  <td>{price}</td>
                  <td>
                    {close === undefined ? "–" : gapText(item, close)}
                    {close !== undefined && isReached(item, close) && (
                      <b className="reached">도달</b>
                    )}
                  </td>
                  <td>
                    <button
                      type="button"
                      aria-label={`${myPriceTitle(item)} ${price} 지우기`}
                      onClick={() => myPrices.update((all) => removePrice(all, code, item.price))}
                    >
                      ×
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      {close !== undefined && !full && (
        <form onSubmit={submit}>
          <input
            name="price"
            type="number"
            inputMode="decimal"
            required
            min={MIN_PRICE}
            step="any"
            aria-label="가격"
            placeholder="가격"
          />
          <input
            name="memo"
            maxLength={MEMO_MAX}
            aria-label="메모"
            placeholder="메모(목표, 산 가격)"
          />
          <button type="submit">추가</button>
        </form>
      )}
      {full && <p>종목마다 {MY_PRICES_MAX}개까지입니다. 하나를 지우고 추가하세요.</p>}
      <AlertSwitch />
      {!saved && <p role="status">{note.unsaved}</p>}
    </section>
  );
}
