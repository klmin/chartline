import { pageMetadata } from "@/lib/site";

import { EconomicCalendar } from "../economic-calendar";
import { OutsideLinks } from "../outside-links";

export const metadata = pageMetadata("/calendar");

export default function CalendarPage() {
  return (
    <main className="home calendar">
      <h1 className="visually-hidden">경제 일정</h1>
      <EconomicCalendar />
      <OutsideLinks />
    </main>
  );
}
