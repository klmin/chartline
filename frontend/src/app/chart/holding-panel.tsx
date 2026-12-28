import { type FormEvent, useRef, useState } from "react";

import {
  type Holding,
  holdings,
  HOLDINGS_MAX,
  MIN_AMOUNT,
  moneyText,
  profit,
  removeHolding,
  setHolding,
} from "@/lib/holdings";
import { useStoredValue } from "@/lib/hooks/use-stored-value";

import { Gain } from "../gain";

/** 이 종목을 얼마나, 얼마에 샀는지 적는 칸. close 는 차트의 마지막 종가다 */
export function HoldingPanel({
  code,
  name,
  close,
}: {
  /** 대문자 */
  code: string;
  name: string;
  close: number;
}) {
  const { value: list, saved } = useStoredValue(holdings);
  const own = list?.find((item) => item.code === code);
  const full = !own && (list?.length ?? 0) >= HOLDINGS_MAX;
  const [message, setMessage] = useState<string>();
  const title = useRef<HTMLHeadingElement>(null);
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const [quantity, price] = [Number(form.get("quantity")), Number(form.get("price"))];
    holdings.update((all) => setHolding(all, { code, name, quantity, price }));
    setMessage("적었습니다.");
  };
  const remove = () => {
    holdings.update((all) => removeHolding(all, code));
    setMessage("지웠습니다.");
    title.current?.focus({ preventScroll: true }); // 단추가 사라져 자판의 초점을 잃는다
  };
  return (
    <section aria-label="보유" className="card my-prices">
      <h2 ref={title} tabIndex={-1}>
        보유
      </h2>
      {own && <Summary own={own} close={close} />}
      {full ? (
        <p>보유 종목은 {HOLDINGS_MAX}개까지입니다. 다른 종목을 지우고 적으세요.</p>
      ) : (
        <form className="holding" onSubmit={submit}>
          <Amount name="quantity" label="수량" value={own?.quantity} />
          <Amount name="price" label="산 평균 가격" value={own?.price} />
          <button type="submit">{own ? "고치기" : "저장"}</button>
          {own && (
            <button type="button" onClick={remove}>
              지우기
            </button>
          )}
        </form>
      )}
      {message && <p role="status">{message}</p>}
      {!saved && <p role="status">브라우저에 저장하지 못했습니다. 이 탭에서만 유지됩니다.</p>}
      <p className="muted">
        첫 화면의 보유 종목에 모아 보입니다. 지금 쓰는 브라우저나 앱에만 저장하고 서버로 보내지
        않습니다. 수수료·세금·배당은 넣지 않습니다. 액면분할이 있으면 수량과 가격을 고쳐 적으세요.
      </p>
    </section>
  );
}

function Summary({ own, close }: { own: Holding; close: number }) {
  const { value, gain, ratio } = profit(own, close);
  return (
    <p>
      마지막 종가로 {moneyText(own.code, value)}, <Gain code={own.code} gain={gain} ratio={ratio} />
    </p>
  );
}

function Amount({ name, label, value }: { name: string; label: string; value?: number }) {
  return (
    <label>
      {label}
      <input
        key={value} // 저장한 값이 바뀌면(다른 탭 포함) 그 값으로 다시 채운다
        name={name}
        type="number"
        inputMode="decimal"
        required
        min={MIN_AMOUNT}
        step="any"
        defaultValue={value}
      />
    </label>
  );
}
