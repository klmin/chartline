import type { ReactNode } from "react";

import { tickerText } from "@/lib/symbol-name";

import { MarketIcon } from "./market-icon";

/** 그림 옆에 이름, 그 아래에 작은 글씨. 종목을 보이는 곳마다 같은 모양으로 쓴다 */
export function SymbolName({
  code,
  name,
  note = tickerText(code),
}: {
  code: string;
  name: string;
  note?: ReactNode;
}) {
  return (
    <span className="symbol-name">
      <MarketIcon code={code} name={name} />
      <span>
        <b>{name}</b>
        {note && note !== name && <small> {note}</small>}
      </span>
    </span>
  );
}
