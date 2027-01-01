// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { sourceOf } from "./visits";

const ENTRY = { search: "", referrer: "", host: "chart.test", reloaded: false };

describe("sourceOf", () => {
  it.each([
    ["https://www.google.com/search?q=secret", "google.com"],
    ["https://m.search.naver.com/", "m.search.naver.com"],
    ["android-app://com.kakao.talk/", "com.kakao.talk"],
    ["", "direct"],
    ["이상한 값", "direct"],
    ["https://chart.test/compare", undefined],
  ])("%s 에서 왔으면 %s", (referrer, source) => {
    expect(sourceOf({ ...ENTRY, referrer })).toBe(source);
  });

  it("utm_source 가 있으면 그것을 쓰고, 이상하면 쓰지 않는다", () => {
    const referrer = "https://t.co/x";
    expect(sourceOf({ ...ENTRY, referrer, search: "?utm_source=KakaoTalk" })).toBe("kakaotalk");
    expect(sourceOf({ ...ENTRY, referrer, search: "?utm_source=<b>" })).toBe("t.co");
  });

  it("새로 고친 것은 들어온 것이 아니다", () => {
    const referrer = "https://google.com/";
    expect(sourceOf({ ...ENTRY, referrer, reloaded: true })).toBeUndefined();
  });
});

describe("sendVisit", () => {
  const fetchMock = vi.fn();
  const bodies = () => fetchMock.mock.calls.map(([, { body }]) => JSON.parse(body));

  /** 화면을 새로 연 것처럼 모듈을 다시 읽는다 */
  async function open(protocol: string) {
    vi.resetModules();
    vi.stubGlobal("location", { protocol, host: "chart.test", search: "" });
    return (await import("./visits")).sendVisit;
  }

  beforeEach(() => {
    fetchMock.mockReset().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("performance", { getEntriesByType: () => [] });
    vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", "/");
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it("유입은 처음 연 화면에서만 보낸다", async () => {
    const sendVisit = await open("https:");
    sendVisit("/", null);
    sendVisit("/chart", "AAPL");
    expect(fetchMock.mock.calls[0]![0]).toBe("/api/visits");
    expect(bodies()).toEqual([
      { path: "/", source: "direct" },
      { path: "/chart", symbol: "AAPL" },
    ]);
  });

  it("로컬과 PC 앱에서는 보내지 않는다", async () => {
    (await open("http:"))("/", null);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("보내지 못해도 조용하다", async () => {
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
    const sendVisit = await open("https:");
    expect(() => sendVisit("/", null)).not.toThrow();
  });
});
