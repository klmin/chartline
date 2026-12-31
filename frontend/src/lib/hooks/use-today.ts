import { useSyncExternalStore } from "react";

import { isoDate } from "@/lib/chart-data";
import { koreaDay } from "@/lib/earnings";

const today = () => isoDate(new Date());

function subscribe(notify: () => void) {
  const timer = setInterval(notify, 60_000);
  document.addEventListener("visibilitychange", notify); // 가려진 동안은 타이머가 늦는다
  return () => {
    clearInterval(timer);
    document.removeEventListener("visibilitychange", notify);
  };
}

/** 오늘(yyyy-mm-dd, 현지). 화면을 켜 둔 채 날이 바뀌면 다시 그린다. 정적 HTML 에서는 null */
export const useToday = () => useSyncExternalStore<string | null>(subscribe, today, () => null);

const koreaToday = () => koreaDay(new Date());

/** 오늘(yyyy-mm-dd, 한국) */
export const useKoreaToday = () =>
  useSyncExternalStore<string | null>(subscribe, koreaToday, () => null);
