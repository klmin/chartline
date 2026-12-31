import type { IRange, ITimeScaleApi, Logical, Time } from "lightweight-charts";

const MIN_BARS = 5; // 이보다 더 확대하지 않는다

type Pair = { distance: number; x: number };

/**
 * 두 손가락으로 시간축을 늘리고 줄인다. 라이브러리의 것은 한 손가락이 먼저 닿아 조금 움직이거나 눌러 있으면
 * 둘째 손가락을 무시해, 실제 손으로는 거의 되지 않는다. 라이브러리보다 먼저 받아 대신 처리한다.
 */
export function pinchZoom(element: HTMLElement, scale: ITimeScaleApi<Time>) {
  let start: (Pair & { range: IRange<Logical> }) | null = null;
  let pinched = false; // 손을 모두 뗄 때까지 이어진다. 남은 손가락이 차트를 끌거나 날을 고르지 않게 한다

  const measure = ([a, b]: TouchList): Pair => ({
    distance: Math.max(Math.hypot(a!.clientX - b!.clientX, a!.clientY - b!.clientY), 1),
    x: (a!.clientX + b!.clientX) / 2 - element.getBoundingClientRect().left,
  });
  const begin = ({ touches }: TouchEvent) => {
    if (touches.length === 1) pinched = false;
    // 손가락에 걸린 길게 누르기를 끈다. 두면 확대하는 도중 십자선이 켜진다. 창마다 따로 걸리고 이 터치에도
    // 새로 걸릴 수 있어, 라이브러리가 처리한 뒤에 닿아 있는 창마다 알린다
    if (touches.length === 2) {
      const targets = new Set([...touches].map(({ target }) => target));
      setTimeout(() => targets.forEach((it) => it.dispatchEvent(new Event("touchcancel"))));
    }
    const range = touches.length === 2 ? scale.getVisibleLogicalRange() : null;
    start = range && { ...measure(touches), range };
    pinched ||= !!start;
  };
  const move = (event: TouchEvent) => {
    if (!pinched) return;
    event.preventDefault();
    event.stopPropagation();
    if (!start || event.touches.length !== 2) return;
    const { distance, x } = measure(event.touches);
    const { from, to } = start.range;
    const width = scale.width();
    const bars = Math.max(((to - from) * start.distance) / distance, MIN_BARS);
    const held = from + ((to - from) * start.x) / width; // 손가락 사이에 있던 봉을 그 자리에 둔다
    const left = held - (bars * x) / width;
    scale.setVisibleLogicalRange({ from: left, to: left + bars });
  };
  const end = (event: Event) => {
    if (!("touches" in event)) return; // begin 이 보낸 touchcancel
    start = null;
    // 라이브러리가 이 터치를 누른 것으로 알린 뒤에 푼다
    if ((event as TouchEvent).touches.length === 0) setTimeout(() => (pinched = false));
  };

  const capture = { capture: true, passive: false };
  element.addEventListener("touchstart", begin, capture);
  element.addEventListener("touchmove", move, capture);
  element.addEventListener("touchend", end, capture);
  element.addEventListener("touchcancel", end, capture);
  return {
    pinched: () => pinched,
    detach: () => {
      element.removeEventListener("touchstart", begin, capture);
      element.removeEventListener("touchmove", move, capture);
      element.removeEventListener("touchend", end, capture);
      element.removeEventListener("touchcancel", end, capture);
    },
  };
}
