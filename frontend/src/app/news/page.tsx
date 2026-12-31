import { pageMetadata } from "@/lib/site";

import { OutsideLinks } from "../outside-links";
import { MarketNews } from "./market-news";

export const metadata = pageMetadata("/news");

const LINKS = [
  {
    name: "네이버 금융 뉴스",
    href: "https://finance.naver.com/news/",
    meaning: "국내 증시와 경제 뉴스.",
  },
  {
    name: "야후 파이낸스 뉴스",
    href: "https://finance.yahoo.com/news/",
    meaning: "미국 증시와 경제 뉴스(영어).",
  },
];

export default function NewsPage() {
  return (
    <main className="home">
      <h1 className="visually-hidden">뉴스</h1>
      <MarketNews />
      <OutsideLinks links={LINKS} />
    </main>
  );
}
