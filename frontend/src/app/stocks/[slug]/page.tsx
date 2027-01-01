import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { compareHref } from "@/lib/compare";
import { metadataOf } from "@/lib/site";
import { findStock, STOCK_GROUPS, stockPath, STOCKS, stockTitle } from "@/lib/stocks";

import { MarketIcon } from "../../market-icon";
import { SymbolName } from "../../symbol-name";
import { StockNow } from "./stock-now";

type Props = { params: Promise<{ slug: string }> };

export const dynamicParams = false;
export const generateStaticParams = () => STOCKS.map(({ slug }) => ({ slug }));

async function stockOf({ params }: Props) {
  return findStock((await params).slug) ?? notFound();
}

export async function generateMetadata(props: Props): Promise<Metadata> {
  const stock = await stockOf(props);
  return metadataOf(stockPath(stock), {
    title: `${stockTitle(stock)} 주가 차트, ${stock.etf ? "배당(분배금)" : "배당, 실적 발표일"}`,
    description: `${stock.about} 지지선과 저항선을 그린 차트와 배당 기록을 봅니다.`,
  });
}

/** 회사 설명과 이어지는 종목은 파일에 들어가 검색 로봇이 읽는다. 바뀌는 값은 StockNow 가 연 뒤에 받는다(ADR 0060) */
export default async function StockPage(props: Props) {
  const stock = await stockOf(props);
  const { code, name, about, group } = stock;
  const peers = STOCK_GROUPS.find((item) => item.name === group)!.stocks.filter(
    (peer) => peer.code !== code,
  );
  return (
    <main className="stocks">
      <section className="card stock-about">
        <h1>
          <MarketIcon code={code} name={name} />
          {stockTitle(stock)}
        </h1>
        <p>{about}</p>
        <p className="stock-actions">
          <Link href={{ pathname: "/chart", query: { code } }} className="button">
            지지선·저항선 차트 보기
          </Link>
          <Link href={compareHref([code])} className="button">
            다른 종목과 비교
          </Link>
        </p>
      </section>
      <StockNow code={code} name={name} etf={stock.etf} />
      <section className="card">
        <h2>{group} 종목 더 보기</h2>
        <ul className="stock-links">
          {peers.map((peer) => (
            <li key={peer.code}>
              <Link href={stockPath(peer)} prefetch={false}>
                <SymbolName code={peer.code} name={peer.name} />
              </Link>
            </li>
          ))}
        </ul>
        <p>
          <Link href="/stocks">주요 종목 모두 보기</Link>
        </p>
      </section>
    </main>
  );
}
