import { expect, it } from "vitest";

import { googleCalendarUrl, icsFile } from "./calendar-export";
import type { Entry } from "./month-calendar";

const FOMC: Entry = {
  kind: "release",
  short: "FOMC",
  name: "FOMC(연준 금리 결정)",
  at: "2027-01-27T14:00:00-05:00",
};
const DIVIDEND: Entry = {
  kind: "dividend",
  short: "버라이즌",
  name: "버라이즌",
  code: "VZ",
  note: "배당락일",
};
const EARNINGS: Entry = { ...DIVIDEND, kind: "earnings", note: "실적 발표 예상" };
const unfold = (file: string) => file.replaceAll("\r\n ", "").split("\r\n");

it("발표는 그 시각에, 나머지는 종일로 적는다", () => {
  const timed = new URL(googleCalendarUrl("2027-01-28", FOMC)).searchParams;
  expect(timed.get("text")).toBe("미국 FOMC(연준 금리 결정) 발표");
  expect(timed.get("dates")).toBe("20270127T190000Z/20270127T193000Z");
  const whole = new URL(googleCalendarUrl("2027-12-31", DIVIDEND)).searchParams;
  expect(whole.get("text")).toBe("버라이즌(VZ) 배당락일");
  expect(whole.get("dates")).toBe("20271231/20280101");
  expect(whole.get("details")).toContain("전 거래일까지");
  const guess = new URL(googleCalendarUrl("2027-01-28", EARNINGS)).searchParams;
  expect(guess.get("details")).toContain("바뀔 수 있습니다");
});

it("하루의 일정을 파일 하나에 담는다", () => {
  const file = icsFile("2027-01-28", [FOMC, DIVIDEND, EARNINGS], new Date("2027-01-01T00:00:00Z"));
  const lines = unfold(file);
  expect(lines[0]).toBe("BEGIN:VCALENDAR");
  expect(lines.slice(-2)).toEqual(["END:VCALENDAR", ""]);
  expect(lines.filter((line) => line === "BEGIN:VEVENT")).toHaveLength(3);
  expect(lines).toContain("DTSTAMP:20270101T000000Z");
  expect(lines).toContain("DTSTART:20270127T190000Z");
  expect(lines).toContain("DTSTART;VALUE=DATE:20270128");
  expect(lines).toContain("DTEND;VALUE=DATE:20270129");
  expect(lines.filter((line) => line.startsWith("TRIGGER"))).toEqual([
    "TRIGGER:-PT10M",
    "TRIGGER:-P3DT15H",
    "TRIGGER:-PT15H",
  ]);
  const ids = lines.filter((line) => line.startsWith("UID"));
  expect(new Set(ids).size).toBe(3);
});

it("파일의 모양을 그대로 지킨다", () => {
  const file = icsFile("2027-01-08", [DIVIDEND], new Date("2027-01-01T00:00:00Z"));
  expect(unfold(file)).toEqual([
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//chartline//KO",
    "BEGIN:VEVENT",
    "UID:2027-01-08-dividend-VZ@chart.klmin.dev",
    "DTSTAMP:20270101T000000Z",
    "DTSTART;VALUE=DATE:20270108",
    "DTEND;VALUE=DATE:20270109",
    "SUMMARY:버라이즌(VZ) 배당락일",
    "DESCRIPTION:현지 날짜입니다.\\n배당을 받으려면 배당락일의 전 거래일까지 사야 합니다.\\nhttps://chart.klmin.dev/chart?code=VZ",
    "TRANSP:TRANSPARENT",
    "BEGIN:VALARM",
    "ACTION:DISPLAY",
    "DESCRIPTION:버라이즌(VZ) 배당락일",
    "TRIGGER:-P3DT15H",
    "END:VALARM",
    "END:VEVENT",
    "END:VCALENDAR",
    "",
  ]);
});

it.each([
  [{ ...DIVIDEND, code: "005930.KS" }, false, false],
  [DIVIDEND, true, false], // 하루 늦게 사도 되는 것으로 읽히지 않게 한다
  [EARNINGS, true, true],
  [{ ...EARNINGS, code: "7203.T" }, true, false], // 한국과 시차가 거의 없다
  [FOMC, false, false], // 시각이 있어 한국 시간으로 보인다
  [{ kind: "holiday", short: "", name: "한국 휴장: 설 연휴" }, false, false],
  [{ kind: "holiday", short: "", name: "미국 휴장: 성탄절" }, true, true],
] as [Entry, boolean, boolean][])("현지 날짜와 시차를 알린다(%#)", (entry, abroad, dawn) => {
  const details = new URL(googleCalendarUrl("2027-01-28", entry)).searchParams.get("details")!;
  expect([details.includes("현지 날짜"), details.includes("다음 날 새벽")]).toEqual([abroad, dawn]);
});

it("특수문자를 지키고 75바이트에서 글자를 깨지 않고 접는다", () => {
  const name = `가,나;다\\라 ${"한글🎉".repeat(30)}`;
  const file = icsFile("2027-01-28", [{ ...FOMC, name }]);
  for (const line of file.split("\r\n"))
    expect(new TextEncoder().encode(line).length).toBeLessThanOrEqual(75);
  expect(unfold(file).filter((line) => line.includes("가\\,나"))).toHaveLength(2); // 제목과 알림
  expect(unfold(file)).toContain(`SUMMARY:미국 가\\,나\\;다\\\\라 ${"한글🎉".repeat(30)} 발표`);
});
