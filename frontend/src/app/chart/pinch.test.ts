// @vitest-environment jsdom
import type { ITimeScaleApi, Time } from "lightweight-charts";
import { expect, it, vi } from "vitest";

import { pinchZoom } from "./pinch";

const setup = () => {
  const setVisibleLogicalRange = vi.fn();
  const element = document.createElement("div");
  const inner = element.appendChild(document.createElement("canvas"));
  const other = element.appendChild(document.createElement("canvas")); // 둘째 손가락은 옆 창에
  const library = vi.fn();
  inner.addEventListener("touchmove", library);
  const cancelled = vi.fn();
  inner.addEventListener("touchcancel", cancelled);
  other.addEventListener("touchcancel", cancelled);
  const scale = {
    width: () => 200,
    getVisibleLogicalRange: () => ({ from: 0, to: 100 }),
    setVisibleLogicalRange,
  } as unknown as ITimeScaleApi<Time>;
  const pinch = pinchZoom(element, scale);
  const touch = (type: string, ...xs: number[]) => {
    const event = new Event(type, { bubbles: true, cancelable: true });
    Object.assign(event, {
      touches: xs.map((clientX, i) => ({ clientX, clientY: 0, target: i ? other : inner })),
    });
    inner.dispatchEvent(event);
    return event;
  };
  return { pinch, touch, library, cancelled, setVisibleLogicalRange };
};

it("한 손가락이 먼저 움직였어도, 둘째 손가락이 닿으면 가운데 봉을 두고 늘린다", () => {
  const { pinch, touch, library, setVisibleLogicalRange } = setup();
  touch("touchstart", 80);
  touch("touchmove", 90);
  expect(library).toHaveBeenCalledTimes(1); // 한 손가락은 라이브러리가 맡는다
  touch("touchstart", 80, 120);
  expect(touch("touchmove", 60, 140).defaultPrevented).toBe(true);
  expect(setVisibleLogicalRange).toHaveBeenLastCalledWith({ from: 25, to: 75 });
  touch("touchmove", 0, 200_000);
  const { from, to } = setVisibleLogicalRange.mock.lastCall![0];
  expect(to - from).toBeCloseTo(5);

  touch("touchend", 60);
  touch("touchmove", 20);
  expect(library).toHaveBeenCalledTimes(1); // 남은 손가락은 차트를 끌지 않는다
  expect(pinch.pinched()).toBe(true);
  touch("touchend");
  touch("touchstart", 50);
  expect(pinch.pinched()).toBe(false);
});

it("확대를 시작하면 첫 손가락의 길게 누르기를 끄고, 손을 떼면 다시 누를 수 있다", async () => {
  const { pinch, touch, cancelled, setVisibleLogicalRange } = setup();
  touch("touchstart", 80);
  expect(cancelled).not.toHaveBeenCalled();
  touch("touchstart", 80, 120);
  await vi.waitFor(() => expect(cancelled).toHaveBeenCalledTimes(2)); // 두 창 모두
  touch("touchmove", 60, 140); // 그 뒤에도 확대는 이어진다
  expect(setVisibleLogicalRange).toHaveBeenLastCalledWith({ from: 25, to: 75 });
  touch("touchend");
  expect(pinch.pinched()).toBe(true); // 이 터치를 누른 것으로 알릴 때까지
  await vi.waitFor(() => expect(pinch.pinched()).toBe(false));
});

it("떼어 내면 더 듣지 않는다", () => {
  const { pinch, touch, setVisibleLogicalRange } = setup();
  pinch.detach();
  touch("touchstart", 80, 120);
  touch("touchmove", 60, 140);
  expect(setVisibleLogicalRange).not.toHaveBeenCalled();
});
