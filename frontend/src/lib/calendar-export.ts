import { countryOf } from "./symbol-name";
import type { Entry } from "./month-calendar";
import { SITE_URL } from "./site";

const TIMED_MINUTES = 30; // 발표에는 끝이 없어 이만큼 자리를 잡는다
const LINE_BYTES = 75; // 한 줄의 상한(RFC 5545 3.1)

/** 종일 일정은 그날의 0시가 기준이라 P3DT15H 는 나흘 전 오전 9시다. 주말에 휴장 하루가 붙어도 그 전에 살 수 있다 */
const ALARMS = { timed: "-PT10M", day: "-PT15H", dividend: "-P3DT15H" } as const;

function eventOf(day: string, { kind, name, at, code, note }: Entry) {
  const estimated = note?.endsWith("예상");
  const american = code ? countryOf(code) === "US" : name.startsWith("미국");
  const abroad = american || (code && countryOf(code) !== "KR");
  return {
    // 다른 일정 사이에 놓여도 무엇인지 알 수 있게 적는다
    title: code ? `${name}(${code}) ${note}` : at ? `미국 ${name} 발표` : name,
    details: [
      abroad && "현지 날짜입니다.",
      // 배당락일에 붙이면 하루 늦게 사도 되는 것으로 읽힌다
      american && kind !== "dividend" && "한국에서는 다음 날 새벽일 수 있습니다.",
      estimated && "예상한 날짜라 바뀔 수 있습니다.",
      kind === "dividend" && "배당을 받으려면 배당락일의 전 거래일까지 사야 합니다.",
      `${SITE_URL}/${code ? `chart?code=${encodeURIComponent(code)}` : "calendar"}`,
    ]
      .filter(Boolean)
      .join("\n"),
    ...(at
      ? { start: utc(Date.parse(at)), end: utc(Date.parse(at) + TIMED_MINUTES * 60_000) }
      : { start: compact(day), end: compact(nextDay(day)) }), // 끝은 그날을 넣지 않는다
    alarm: ALARMS[at ? "timed" : kind === "dividend" ? "dividend" : "day"],
  };
}

/** 구글 캘린더의 새 일정 화면. 저장은 그 화면에서 사용자가 한다 */
export function googleCalendarUrl(day: string, entry: Entry): string {
  const { title, details, start, end } = eventOf(day, entry);
  const query = new URLSearchParams({
    action: "TEMPLATE",
    text: title,
    dates: `${start}/${end}`,
    details,
  });
  return `https://calendar.google.com/calendar/render?${query}`;
}

/** 하루의 일정을 담은 iCalendar 파일(RFC 5545). 같은 일정을 다시 넣어도 하나로 남게 UID 를 고정한다 */
export function icsFile(day: string, entries: readonly Entry[], now = new Date()): string {
  const lines = entries.flatMap((entry) => {
    const { title, details, start, end, alarm } = eventOf(day, entry);
    const type = entry.at ? "" : ";VALUE=DATE";
    const id = encodeURIComponent(entry.code ?? entry.name);
    return [
      "BEGIN:VEVENT",
      `UID:${day}-${entry.kind}-${id}@${new URL(SITE_URL).host}`,
      `DTSTAMP:${utc(now.getTime())}`,
      `DTSTART${type}:${start}`,
      `DTEND${type}:${end}`,
      `SUMMARY:${escape(title)}`,
      `DESCRIPTION:${escape(details)}`,
      "TRANSP:TRANSPARENT", // 그 시간을 바쁨으로 막지 않는다
      "BEGIN:VALARM",
      "ACTION:DISPLAY",
      `DESCRIPTION:${escape(title)}`,
      `TRIGGER:${alarm}`,
      "END:VALARM",
      "END:VEVENT",
    ];
  });
  return ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//chartline//KO", ...lines, "END:VCALENDAR"]
    .map((line) => `${fold(line)}\r\n`)
    .join("");
}

const compact = (time: string) => time.replace(/[-:]|\.\d+/g, "");
const utc = (time: number) => compact(new Date(time).toISOString());
const nextDay = (day: string) => new Date(Date.parse(day) + 86_400_000).toISOString().slice(0, 10);
const escape = (text: string) => text.replace(/[\\;,]/g, "\\$&").replace(/\n/g, "\\n");

/** 긴 줄은 글자가 깨지지 않는 곳에서 접는다. 이어지는 줄은 빈칸으로 시작한다 */
function fold(line: string): string {
  let folded = "";
  let used = 0;
  for (const letter of line) {
    const size = new TextEncoder().encode(letter).length;
    if (used + size > LINE_BYTES) {
      folded += "\r\n ";
      used = 1;
    }
    folded += letter;
    used += size;
  }
  return folded;
}
