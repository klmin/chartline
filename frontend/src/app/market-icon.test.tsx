// @vitest-environment jsdom
import { cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { MarketIcon } from "./market-icon";

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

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

  it.each([
    "^NDX",
    "NQ=F",
    "ES=F",
    "^SOX",
    "000001.SS",
    "^STOXX50E",
    "JPYKRW=X",
    "EURKRW=X",
    "JPY=X",
    "EURUSD=X",
  ])("%s 는 이름의 첫 글자가 아니라 국기나 기호다", (code) => {
    const element = icon(code);
    expect(element.classList.contains("flag") || element.getAttribute("data-text")).toBeTruthy();
    expect(element.getAttribute("data-text")).not.toBe("이");
  });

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
    expect(nvidia.querySelector("img")).toBeNull(); // 키가 없다
  });

  it("로고를 다 받으면 글자와 국기를 대신한다", () => {
    vi.stubEnv("NEXT_PUBLIC_LOGO_DEV_KEY", "pk_test");
    const element = icon("AAPL", "애플");
    const logo = element.querySelector("img")!;
    expect(element.getAttribute("data-text")).toBe("AAPL");
    expect(logo.style.opacity).toBe("0");
    fireEvent.load(logo);
    expect(element.querySelector("img")).toBe(logo); // 다시 받지 않는다
    expect(logo.style.opacity).toBe("1");
    expect(element.getAttribute("data-text")).toBe("");
    expect(element.querySelector("svg")).toBeNull();
  });

  it("로고를 받지 못하면 글자와 국기가 그대로다", () => {
    vi.stubEnv("NEXT_PUBLIC_LOGO_DEV_KEY", "pk_test");
    const element = icon("AAPL", "애플");
    fireEvent.error(element.querySelector("img")!);
    expect(element.getAttribute("data-text")).toBe("AAPL");
    expect(element.querySelector("svg")).toBeTruthy();
    expect(element.querySelector("img")!.style.opacity).toBe("0");
  });

  it("종목이 바뀌면 새 로고를 받을 때까지 새 글자를 보인다", () => {
    vi.stubEnv("NEXT_PUBLIC_LOGO_DEV_KEY", "pk_test");
    const { container, rerender } = render(<MarketIcon code="AAPL" name="애플" />);
    fireEvent.load(container.querySelector("img")!);
    rerender(<MarketIcon code="NVDA" name="엔비디아" />);
    expect(container.firstElementChild!.getAttribute("data-text")).toBe("NVDA");
  });

  it("그림을 정해 둔 것은 로고를 받지 않는다", () => {
    vi.stubEnv("NEXT_PUBLIC_LOGO_DEV_KEY", "pk_test");
    for (const code of ["^GSPC", "CL=F", "BTC-USD"]) {
      expect(icon(code).querySelector("img")).toBeNull();
    }
  });
});
