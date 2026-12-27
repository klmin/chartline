/** 구름을 이루는 두 선의 한 봉. x·a·b 는 화면 좌표라 y 가 작을수록 위다 */
export type CloudPoint = { x: number; a: number; b: number };
export type CloudArea = { rising: boolean; points: CloudPoint[] };

/** 두 선 사이를 a 가 위인 곳과 아래인 곳으로 나눈다. 엇갈리는 자리에서 자르고, 값이 없는 봉(null)에서 끊는다 */
export function cloudAreas(points: readonly (CloudPoint | null)[]): CloudArea[] {
  const areas: CloudArea[] = [];
  let area: CloudArea | undefined;
  const open = (rising: boolean, first: CloudPoint) => {
    area = { rising, points: [first] };
    areas.push(area);
  };
  for (const point of points) {
    if (!point) {
      area = undefined;
      continue;
    }
    if (!area) {
      open(point.a <= point.b, point);
      continue;
    }
    const last = area.points.at(-1)!;
    const [before, after] = [last.b - last.a, point.b - point.a];
    if (area.rising ? after < 0 : after > 0) {
      const t = before / (before - after);
      const y = last.a + (point.a - last.a) * t;
      const cross = { x: last.x + (point.x - last.x) * t, a: y, b: y };
      area.points.push(cross);
      open(!area.rising, cross);
    }
    area.points.push(point);
  }
  return areas;
}
