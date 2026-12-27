// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { FullscreenButton } from "./fullscreen-button";

afterEach(cleanup);

function setup(enabled: boolean) {
  const target = document.createElement("section");
  let element: Element | null = null;
  const change = (next: Element | null) => async () => {
    element = next;
    act(() => void document.dispatchEvent(new Event("fullscreenchange")));
  };
  target.requestFullscreen = vi.fn(change(target));
  Object.defineProperties(document, {
    fullscreenEnabled: { value: enabled, configurable: true },
    fullscreenElement: { get: () => element, configurable: true },
    exitFullscreen: { value: change(null), configurable: true },
  });
  render(<FullscreenButton target={{ current: target }} />);
}

it("켜고 끈다. 단추 이름이 지금 상태를 따라간다", () => {
  setup(true);
  fireEvent.click(screen.getByRole("button", { name: "전체 화면" }));
  fireEvent.click(screen.getByRole("button", { name: "전체 화면 끝내기" }));
  expect(screen.getByRole("button").textContent).toBe("전체 화면");
});

it("지원하지 않으면 두지 않는다", () => {
  setup(false);
  expect(screen.queryByRole("button")).toBeNull();
});
