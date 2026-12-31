import type { FedRates } from "@/lib/api/rates";

type Meeting = FedRates["meetings"][number];

const KOREA = new Intl.DateTimeFormat("ko-KR", {
  month: "long",
  day: "numeric",
  weekday: "short",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
  timeZone: "Asia/Seoul",
});

/** 한국 시간: "1월 28일 (목) 04:00" */
export const koreaTimeText = (at: string) => KOREA.format(new Date(at));

/** "2027-01-26~27". 달이 바뀌면 "2027-08-31~09-01" */
export const meetingDaysText = ({ start, end }: Pick<Meeting, "start" | "end">) =>
  `${start}~${end.slice(0, 7) === start.slice(0, 7) ? end.slice(8) : end.slice(5)}`;

/** "동결", "0.25%p 인상", "0.50%p 인하" */
export const changeText = (bp: number) =>
  bp === 0 ? "동결" : `${(Math.abs(bp) / 100).toFixed(2)}%p ${bp > 0 ? "인상" : "인하"}`;

/** 5% 단위로 반올림한 값이라 "약" 을 붙인다. 1 도 확실하다는 뜻이 아니다 */
export const probabilityText = (probability: number) =>
  probability >= 1 ? "95% 넘음" : `약 ${Math.round(probability * 100)}%`;
