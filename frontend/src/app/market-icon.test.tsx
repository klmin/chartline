// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { MarketIcon } from "./market-icon";

afterEach(cleanup);

const icon = (code: string, name = "이름") =>
  render(<MarketIcon code={code} name={name} />).container.firstElementChild!;

describe("MarketIcon", () => {
  it.each(["^GSPC", "^VIX", "CL=F", "HG=F", "BTC-USD", "AAPL", "constructor"])(
    "%s 는 읽지 않는 그림이다",
    (code) => {
      const element = icon(code);
      expect(element.getAttribute("aria-hidden")).toBe("true");
      expect(element.textContent).toBe("");
    },
  );

  it("그림을 정해 두지 않은 종목은 티커나 이름의 첫 글자와 나라의 국기다", () => {
    const nvidia = icon("NVDA", "엔비디아");
    expect(nvidia.getAttribute("data-text")).toBe("NVDA");
    expect(nvidia.querySelector("svg")).toBeTruthy();
    const samsung = icon("005930.KS", "삼성전자");
    expect(samsung.getAttribute("data-text")).toBe("삼");
    expect(samsung.querySelector("svg")).toBeTruthy();
    const doge = icon("DOGE-USD", "dogecoin");
    expect(doge.getAttribute("data-text")).toBe("DOGE");
    expect(doge.querySelector("svg")).toBeNull();
  });
});
