"use client";

import Link from "next/link";
import { useRef, useState } from "react";

import { currencyOf, unitPriceText } from "@/lib/holdings";
import { useStorageNote } from "@/lib/hooks/use-storage-note";
import { useStoredValue } from "@/lib/hooks/use-stored-value";
import {
  addSale,
  realized,
  removeSale,
  type Sale,
  sales,
  salesIn,
  saleTotals,
  saleYears,
} from "@/lib/sales";

import { Gain } from "./gain";
import { InfoTitle } from "./info";
import { SymbolName } from "./symbol-name";

const SHOWN = 10; // 먼저 보이는 수

/** 해마다 판 기록과 손익. 기록은 종목 차트의 "보유"에서 팔 때 생긴다. 없으면 그리지 않는다 */
export function Sales() {
  const { value, saved } = useStoredValue(sales);
  const [removed, setRemoved] = useState<Sale>();
  const [picked, setPicked] = useState<string>();
  const [all, setAll] = useState(false);
  const title = useRef<HTMLHeadingElement>(null);
  const note = useStorageNote();
  const list = value ?? [];
  if (list.length === 0 && !removed) return null; // 마지막 것을 지워도 되돌릴 수 있어야 한다

  const years = saleYears(list);
  const year = picked && years.includes(picked) ? picked : years[0];
  const items = year ? salesIn(list, year) : [];
  const change = (next: Sale | undefined, update: () => void) => {
    update();
    setRemoved(next);
    title.current?.focus({ preventScroll: true }); // 누른 단추가 사라진다
  };
  return (
    <section aria-label="판 기록" className="card holdings">
      <InfoTitle title="판 기록" titleRef={title}>
        종목 차트의 &quot;보유&quot;에서 &quot;팔았어요&quot;를 누르면 남습니다. {note.kept} 손익은
        산 평균 가격으로 세고 수수료·세금·배당은 넣지 않아, 세금 신고에 쓸 금액과 다릅니다.
      </InfoTitle>
      {year && (
        <>
          <label>
            해{" "}
            <select
              value={year}
              onChange={(e) => {
                setPicked(e.target.value);
                setAll(false);
              }}
            >
              {years.map((y) => (
                <option key={y} value={y}>
                  {y}년
                </option>
              ))}
            </select>
          </label>
          <div className="scroll" role="region" aria-label="판 기록 표" tabIndex={0}>
            <table>
              <thead>
                <tr>
                  <th scope="col">종목</th>
                  <th scope="col">손익</th>
                  <th scope="col">판 날</th>
                  <th scope="col">수량</th>
                  <th scope="col">산 평균 가격</th>
                  <th scope="col">판 가격</th>
                  <td />
                </tr>
              </thead>
              <tbody>
                {(all ? items : items.slice(0, SHOWN)).map((sale) => (
                  <tr key={sale.id}>
                    <th scope="row">
                      <Link href={{ pathname: "/chart", query: { code: sale.code } }}>
                        <SymbolName code={sale.code} name={sale.name} />
                      </Link>
                    </th>
                    <td>
                      <Gain code={sale.code} {...realized(sale)} />
                    </td>
                    <td>{sale.date}</td>
                    <td>{sale.quantity.toLocaleString("ko-KR", { maximumFractionDigits: 8 })}</td>
                    <td>{unitPriceText(sale.code, sale.cost)}</td>
                    <td>{unitPriceText(sale.code, sale.price)}</td>
                    <td>
                      <button
                        type="button"
                        aria-label={`${sale.date} ${sale.name} 판 기록 지우기`}
                        onClick={() =>
                          change(sale, () => sales.update((now) => removeSale(now, sale.id)))
                        }
                      >
                        ×
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                {saleTotals(items).map(({ unit, code, gain, ratio }) => (
                  <tr key={unit}>
                    <th scope="row">{unit} 합계</th>
                    <td>
                      <Gain code={code} gain={gain} ratio={ratio} />
                    </td>
                    <td colSpan={5} />
                  </tr>
                ))}
              </tfoot>
            </table>
          </div>
        </>
      )}
      {items.length > SHOWN && (
        <button type="button" aria-expanded={all} onClick={() => setAll((on) => !on)}>
          {all ? "최근 것만 보기" : `${items.length - SHOWN}개 더 보기`}
        </button>
      )}
      {removed && (
        <p role="status">
          {removed.date} {removed.name} 기록을 지웠습니다. 보유 수량은 그대로입니다.{" "}
          <button
            type="button"
            onClick={() => change(undefined, () => sales.update((now) => addSale(now, removed)))}
          >
            되돌리기
          </button>
        </p>
      )}
      {!saved && (
        <p role="alert">
          판 기록을 저장하지 못했습니다. 이 탭을 닫으면 바뀐 것이 사라질 수 있습니다.
        </p>
      )}
      {items.some(({ code }) => !currencyOf(code)) && (
        <p>통화를 알 수 없는 종목은 합계에 넣지 않았습니다.</p>
      )}
    </section>
  );
}
