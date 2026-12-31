import { pageMetadata } from "@/lib/site";

import { EconomicCalendar } from "../economic-calendar";
import { OutsideLinks } from "../outside-links";

export const metadata = pageMetadata("/calendar");

const LINKS = [
  {
    name: "Trading Economics 경제 캘린더",
    href: "https://tradingeconomics.com/calendar",
    meaning: "지표마다 시장 예상치를 함께 보여 줍니다(영어).",
  },
  {
    name: "Investing.com",
    href: "https://www.investing.com/",
    meaning: "경제 캘린더(Economic Calendar) 메뉴에서 시장 예상치를 볼 수 있습니다(영어).",
  },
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

export default function CalendarPage() {
  return (
    <main className="home calendar">
      <h1 className="visually-hidden">경제 일정</h1>
      <EconomicCalendar />
      <OutsideLinks links={LINKS} />
    </main>
  );
}
