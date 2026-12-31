import { describe, expect, it } from "vitest";

import { changeText, koreaTimeText, meetingDaysText, probabilityText } from "./fed-rates";

describe("fed-rates", () => {
  it("발표 시각을 보는 곳과 상관없이 한국 시간으로 적는다", () => {
    expect(koreaTimeText("2027-01-27T14:00:00-05:00")).toBe("1월 28일 (목) 04:00");
    expect(koreaTimeText("2027-06-09T14:00:00-04:00")).toBe("6월 10일 (목) 03:00");
  });

  it("회의 날짜를 줄여 적고, 달이 바뀌면 달도 적는다", () => {
    expect(meetingDaysText({ start: "2027-01-26", end: "2027-01-27" })).toBe("2027-01-26~27");
    expect(meetingDaysText({ start: "2027-08-31", end: "2027-09-01" })).toBe("2027-08-31~09-01");
  });

  it.each([
    [0, "동결"],
    [25, "0.25%p 인상"],
    [-50, "0.50%p 인하"],
  ])("%s bp", (bp, text) => expect(changeText(bp)).toBe(text));

  it("확률은 어림이고 100% 라고 적지 않는다", () => {
    expect(probabilityText(0.55)).toBe("약 55%");
    expect(probabilityText(1)).toBe("95% 넘음");
  });
});
