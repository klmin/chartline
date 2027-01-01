import { expect, it } from "vitest";

import { ApiError } from "@/lib/api/client";

import { agoText, lengthOf, splitLinks, writeError } from "./community";

const links = (text: string) => splitLinks(text).flatMap(({ href }) => href ?? []);

it("https 주소만 링크로 나누고 글자를 잃지 않는다", () => {
  const text = "앞 https://a.com/x?y=1. 뒤 (https://b.com) https://c.com/wiki/A_(B) 끝";

  expect(links(text)).toEqual(["https://a.com/x?y=1", "https://b.com", "https://c.com/wiki/A_(B)"]);
  expect(
    splitLinks(text)
      .map((part) => part.text)
      .join(""),
  ).toBe(text);
});

it.each([
  ["https://a.com입니다", "https://a.com"],
  ["https://a.com/a에서 봤다", "https://a.com/a"],
  ["(https://b.com/c_(d))", "https://b.com/c_(d)"],
  ["HTTPS://A.com:8443/?q=1&r=%20#x.", "HTTPS://A.com:8443/?q=1&r=%20#x"],
])("주소에 붙은 글자는 넣지 않는다: %s", (text, link) => {
  expect(links(text)).toEqual([link]);
});

it.each([
  "https://한글.com",
  "javascript:alert(1)",
  "http://a.com",
  "https://",
  'https://"onmouseover="x',
  "data:text/html,<script>",
  "",
])("링크로 바꾸지 않는다: %s", (text) => {
  expect(links(text)).toEqual([]);
});

it("서버처럼 그림 글자를 하나로 센다", () => {
  expect(lengthOf("  가👍 ")).toBe(2);
});

it("지난 시간을 적는다", () => {
  const now = Date.parse("2027-01-10T00:00:00Z");
  const ago = (ms: number) => agoText(new Date(now - ms).toISOString(), now);

  expect([-5000, 59_000, 61_000, 3_700_000, 90_000_000].map(ago)).toEqual([
    "방금",
    "방금",
    "1분 전",
    "1시간 전",
    "1일 전",
  ]);
  expect(ago(8 * 86_400_000)).toMatch(/^2027\. 1\. \d/);
});

it("쓰지 못한 까닭을 알린다", () => {
  expect(writeError(new ApiError(403, "", "too_new"))).toContain("10분");
  expect(writeError(new ApiError(429, "", "요청이 너무 많다"))).toContain("너무 자주");
  expect(writeError(new ApiError(401, ""))).toContain("로그인");
  expect(writeError(new ApiError(403, "", { odd: 1 }))).toContain("하지 못했습니다");
  expect(writeError(new TypeError())).toContain("하지 못했습니다");
});
