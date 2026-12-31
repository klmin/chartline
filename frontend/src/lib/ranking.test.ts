import { describe, expect, it } from "vitest";

import { amountText, outsideLinks, rankText, sharesText } from "./ranking";

describe("ranking", () => {
  it("큰 수를 짧게 적는다", () => {
    expect(amountText(4_888_480_710_656, "USD")).toBe("4.9조달러");
    expect(amountText(1_200_500_000_000, "KRW")).toBe("1.2조원");
    expect(sharesText(61_690_410)).toBe("6,169만주");
    expect(amountText(161_230_000_000, "USD")).toBe("1,612억달러");
    expect(amountText(9_480_645_102, "USD")).toBe("94.8억달러");
  });

  it("순위 밖과 모르는 것을 구별한다", () => {
    expect(rankText({ market_cap_rank: 3, outside: null })).toBe("3위");
    expect(rankText({ market_cap_rank: null, outside: 100 })).toBe("100위 밖");
    expect(rankText({ market_cap_rank: null, outside: null })).toBeUndefined();
  });

  it("나라마다 공시와 뉴스 화면을 고른다", () => {
    const hrefs = (code: string) => outsideLinks(code).map(({ href }) => href);
    expect(hrefs("005930.KS")).toEqual([
      "https://dart.fss.or.kr/dsab001/main.do?autoSearch=true&textCrpNm=005930",
      "https://finance.naver.com/item/main.naver?code=005930",
      "https://finance.naver.com/item/news.naver?code=005930",
    ]);
    expect(hrefs("BRK-B")[0]).toBe("https://finance.yahoo.com/quote/BRK-B/news/");
    expect(hrefs("BRK-B")[1]).toContain("CIK=BRK-B&");
    expect(outsideLinks("7203.T")).toEqual([]);
  });
});
