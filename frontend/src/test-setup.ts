// jsdom 에는 matchMedia 가 없다. 운영체제가 밝은 화면인 것으로 둔다
if (typeof window !== "undefined") {
  window.matchMedia ??= () =>
    Object.assign(new EventTarget(), { matches: false }) as MediaQueryList;
}
