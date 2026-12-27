// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { MarketIcon } from "./market-icon";

afterEach(cleanup);

const icon = (code: string) => render(<MarketIcon code={code} />).container.firstElementChild;

describe("MarketIcon", () => {
  it.each(["^GSPC", "^VIX", "CL=F", "HG=F", "BTC-USD"])("%s 는 읽지 않는 그림이다", (code) => {
    const element = icon(code)!;
    expect(element.getAttribute("aria-hidden")).toBe("true");
    expect(element.textContent).toBe("");
  });

  it("모르는 종목은 그리지 않는다", () => {
    expect(icon("AAPL")).toBeNull();
    expect(icon("constructor")).toBeNull();
  });
});
