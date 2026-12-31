import { type FormEvent, useRef, useState } from "react";

import { isoDate } from "@/lib/chart-data";
import {
  buyMore,
  exactPriceText,
  type Holding,
  holdings,
  HOLDINGS_MAX,
  MIN_AMOUNT,
  moneyText,
  profit,
  removeHolding,
  sellSome,
  type Traded,
  tradeHolding,
  setHolding,
  unitPriceText,
} from "@/lib/holdings";
import { useStorageNote } from "@/lib/hooks/use-storage-note";
import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { addSale, isDay, newSale, type Sale, sales, SALES_MAX } from "@/lib/sales";
import { isCoin } from "@/lib/symbol-name";

import { InfoTitle } from "../info";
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
  const { saved: recorded } = useStoredValue(sales); // 다 팔아 아래 칸이 사라져도 알려야 한다
  const note = useStorageNote();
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
      <InfoTitle title="보유" titleRef={title}>
        첫 화면의 보유 종목에 모아 보입니다. {note.kept} 수수료·세금·배당은 넣지 않습니다.
        액면분할이 있으면 수량과 가격을 고쳐 적으세요.
      </InfoTitle>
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
      {own && (
        <Trade
          own={own}
          onDone={(text) => {
            setMessage(text);
            title.current?.focus({ preventScroll: true }); // 누른 단추가 꺼지거나 사라진다
          }}
        />
      )}
      {message && <p role="status">{message}</p>}
      {!saved && <p role="status">{note.unsaved}</p>}
      {!recorded && (
        <p role="alert">
          판 기록을 저장하지 못했습니다. 이 탭을 닫으면 사라질 수 있으니 따로 적어 두세요.
        </p>
      )}
    </section>
  );
}

const ownText = ({ code, quantity, price }: Holding, priceText = unitPriceText) =>
  `${quantity.toLocaleString("ko-KR", { maximumFractionDigits: 12 })}${isCoin(code) ? "개" : "주"}, 산 평균 가격 ${priceText(code, price)}`;

/** 판 기록을 남기고 어떻게 됐는지 적는다. 저장하지 못한 것은 칸이 따로 알린다 */
function record(sale: Sale): string {
  sales.update((all) => addSale(all, sale));
  const { value, saved } = sales.current();
  if (!value.some(({ id }) => id === sale.id))
    return "판 것을 뺐습니다. 판 기록이 가득 차 남기지 못했습니다.";
  return saved
    ? "판 것을 빼고 첫 화면의 판 기록에 남겼습니다. 잘못 눌렀으면 그 기록도 지우세요."
    : "판 것을 뺐습니다.";
}

/** 더 사거나 판 것을 적으면 수량과 산 평균 가격을 고친다. 판 것은 기록으로 남긴다 */
function Trade({ own, onDone }: { own: Holding; onDone: (message: string) => void }) {
  const [quantity, setQuantity] = useState("");
  const [price, setPrice] = useState("");
  const today = isoDate(new Date());
  const [picked, setPicked] = useState<string>(); // 고르지 않았으면 켜 둔 채 자정이 지나도 오늘이다
  const day = picked ?? today;
  const { value: sold } = useStoredValue(sales);
  const full = (sold?.length ?? 0) >= SALES_MAX;
  const dated = isDay(day) && day <= today;
  const [amount, paid] = [Number(quantity), Number(price)];
  const ready = amount > 0 && paid > 0;
  const bought = ready ? buyMore(own, amount, paid) : undefined;
  const left = ready ? sellSome(own, amount) : undefined;
  const result = profit({ ...own, quantity: amount }, paid);

  // 화면의 own 은 다른 탭에서 막 바꾼 것보다 옛 값일 수 있다 → 저장된 값에서 고친다
  const apply = (trade: (own: Holding) => Traded, finish: (before: Holding) => string) => {
    const latest = holdings.current().value.find(({ code }) => code === own.code);
    if (!latest || trade(latest) === undefined) {
      onDone("다른 창에서 보유가 바뀌어 반영하지 않았습니다. 지금 수량을 확인하세요.");
      return;
    }
    holdings.update((all) => tradeHolding(all, own.code, trade));
    const done = finish(latest);
    setQuantity("");
    setPrice("");
    setPicked(undefined);
    onDone(`${done} 고치기 전: ${ownText(latest, exactPriceText)}`);
  };
  return (
    <details className="trade">
      <summary>더 사거나 판 것 반영하기</summary>
      <form className="holding" onSubmit={(event) => event.preventDefault()}>
        <label>
          사고판 수량
          <input
            type="number"
            inputMode="decimal"
            min={0}
            step="any"
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
          />
        </label>
        <label>
          사고판 가격
          <input
            type="number"
            inputMode="decimal"
            min={0}
            step="any"
            value={price}
            onChange={(e) => setPrice(e.target.value)}
          />
        </label>
        <label className="wide">
          판 날
          <input type="date" max={today} value={day} onChange={(e) => setPicked(e.target.value)} />
        </label>
        <button
          type="button"
          disabled={!bought}
          onClick={() =>
            apply(
              (now) => buyMore(now, amount, paid),
              () => "산 것을 더했습니다.",
            )
          }
        >
          샀어요
        </button>
        <button
          type="button"
          disabled={left === undefined || !dated}
          onClick={() =>
            apply(
              (now) => sellSome(now, amount),
              (before) => record(newSale(before, amount, paid, day)),
            )
          }
        >
          팔았어요
        </button>
      </form>
      {bought && <p>사면 {ownText(bought)}</p>}
      {ready &&
        (left === undefined ? (
          <p>가진 것보다 많이 팔 수는 없습니다.</p>
        ) : (
          <p>
            팔면 손익 <Gain code={own.code} gain={result.gain} ratio={result.ratio} />
            {left ? `, 남는 것 ${ownText(left)}` : ". 다 팔아 보유에서 지웁니다."}
          </p>
        ))}
      {ready && !dated && <p>판 날은 오늘까지의 날짜로 적으세요.</p>}
      {full && <p>판 기록은 {SALES_MAX}개까지입니다. 더 남기려면 첫 화면에서 지우세요.</p>}
      <p className="muted">
        판 손익은 산 평균 가격으로 셉니다. 판 것은 첫 화면의 &quot;판 기록&quot;에 모입니다. 산 것은
        따로 남기지 않습니다.
      </p>
    </details>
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
