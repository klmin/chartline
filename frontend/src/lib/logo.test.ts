import { describe, expect, it } from "vitest";

import { logoUrl } from "./logo";

const path = (code: string) => {
  const url = logoUrl(code, "pk_test");
  return url && new URL(url).pathname;
};

describe("logoUrl", () => {
  it.each([
    ["NVDA", "/ticker/NVDA"],
    ["BRK-B", "/ticker/BRK-B"], // BRK.B 로 바꾸면 다른 회사의 로고가 온다
    ["005930.KS", "/ticker/005930.KS"],
    ["247540.KQ", "/ticker/247540.KQ"],
    ["7203.T", "/ticker/7203.T"],
    ["DOGE-USD", "/crypto/DOGE"],
    ["XRP-KRW", "/crypto/XRP"],
  ])("%s 는 %s", (code, expected) => {
    expect(path(code)).toBe(expected);
  });

  it.each(["^GSPC", "CL=F", "KRW=X", "000001.SS", "US2Y", "SAP.DE"])(
    "%s 는 로고가 없다",
    (code) => {
      expect(path(code)).toBeUndefined();
    },
  );

  it("없는 로고는 404 로 받는다", () => {
    const query = new URL(logoUrl("NVDA", " pk_test ")!).searchParams;
    expect(query.get("token")).toBe("pk_test");
    expect(query.get("fallback")).toBe("404");
  });

  it("키가 없으면 로고도 없다", () => {
    expect(logoUrl("NVDA", undefined)).toBeUndefined();
    expect(logoUrl("NVDA", " ")).toBeUndefined();
  });
});
