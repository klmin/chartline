import Link from "next/link";

import { pageMetadata } from "@/lib/site";
import { STOCK_GROUPS, stockPath } from "@/lib/stocks";

import { SymbolName } from "../symbol-name";

export const metadata = pageMetadata("/stocks");

export default function StocksPage() {
  return (
    <main className="stocks">
      <section className="card">
        <h1>주요 종목</h1>
        <p>
          많이 찾는 국내·미국 주식과 ETF 입니다. 추천 종목이 아닙니다. 여기에 없는 종목은 위의
          검색에서 찾을 수 있습니다.
        </p>
      </section>
      {STOCK_GROUPS.map(({ name, stocks }) => (
        <section key={name} className="card">
          <h2>{name}</h2>
          <ul className="stock-links">
            {stocks.map((stock) => (
              <li key={stock.code}>
                <Link href={stockPath(stock)} prefetch={false}>
                  <SymbolName code={stock.code} name={stock.name} />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </main>
  );
}
