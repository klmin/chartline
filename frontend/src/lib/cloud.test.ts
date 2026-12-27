import { expect, it } from "vitest";

import { cloudAreas } from "./cloud";

it("엇갈리는 자리에서 잘라 위·아래를 나누고, 값이 없으면 끊는다", () => {
  // y 는 아래로 커진다. 0 에서는 a 가 2 위, 10 에서는 a 가 2 아래 → x 5, y 5 에서 만난다
  const [first, second, third] = [
    { x: 0, a: 4, b: 6 },
    { x: 10, a: 6, b: 4 },
    { x: 30, a: 1, b: 2 },
  ];
  const cross = { x: 5, a: 5, b: 5 };
  expect(cloudAreas([null, first, second, null, third])).toEqual([
    { rising: true, points: [first, cross] },
    { rising: false, points: [cross, second] },
    { rising: true, points: [third] },
  ]);
});

it("닿았다가 다시 벌어지면 나누지 않는다", () => {
  const points = [
    { x: 0, a: 1, b: 2 },
    { x: 1, a: 2, b: 2 },
    { x: 2, a: 1, b: 2 },
  ];
  expect(cloudAreas(points)).toEqual([{ rising: true, points }]);
});
