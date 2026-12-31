// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Info } from "./info";

const button = () => screen.getByRole("button", { name: "배당 설명" });
const isOpen = () => button().getAttribute("aria-expanded") === "true";
const hover = (pointerType = "mouse") => fireEvent.pointerEnter(button(), { pointerType });
const leave = () => {
  fireEvent.pointerLeave(button().parentElement!, { pointerType: "mouse" });
  act(() => void vi.runAllTimers());
};

beforeEach(() => {
  vi.useFakeTimers();
  // jsdom 에는 PointerEvent 의 pointerType 이 없다
  vi.stubGlobal(
    "PointerEvent",
    class extends MouseEvent {
      readonly pointerType: string;
      constructor(type: string, init: PointerEventInit = {}) {
        super(type, init);
        this.pointerType = init.pointerType ?? "";
      }
    },
  );
  render(<Info about="배당">세금을 떼기 전입니다.</Info>);
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("Info", () => {
  it("마우스를 올리면 열리고 떠나면 닫힌다", () => {
    expect(isOpen()).toBe(false);
    hover();
    expect(isOpen()).toBe(true);
    leave();
    expect(isOpen()).toBe(false);
  });

  it("누르면 마우스가 떠나도 남고, 다시 누르면 닫힌다", () => {
    hover();
    fireEvent.click(button());
    leave();
    expect(isOpen()).toBe(true);
    fireEvent.click(button());
    expect(isOpen()).toBe(false);
  });

  it("손가락이 닿은 것만으로는 열지 않는다. 이어지는 누름이 연다", () => {
    hover("touch");
    expect(isOpen()).toBe(false);
    fireEvent.click(button());
    expect(isOpen()).toBe(true);
  });

  it.each([
    ["Esc", () => fireEvent.keyDown(document, { key: "Escape" })],
    ["바깥을 누르면", () => fireEvent.pointerDown(document.body)],
    ["초점이 떠나면", () => fireEvent.focusIn(document.body)],
    ["화면이 움직이면", () => fireEvent.scroll(document)],
  ])("%s 닫는다", (_, close) => {
    fireEvent.click(button());
    fireEvent.pointerDown(screen.getByText("세금을 떼기 전입니다."));
    expect(isOpen()).toBe(true);
    close();
    expect(isOpen()).toBe(false);
  });

  it("한 번에 하나만 연다", () => {
    render(<Info about="실적">예상일입니다.</Info>);
    fireEvent.click(button());
    fireEvent.click(screen.getByRole("button", { name: "실적 설명" }));
    expect(isOpen()).toBe(false);
    expect(screen.getByRole("button", { expanded: true }).getAttribute("aria-label")).toBe(
      "실적 설명",
    );
  });
});
