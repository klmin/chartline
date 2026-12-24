// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";

import { createStoredValue } from "./stored-value";

const KEY = "test.value";
type Value = { a: number; b: number };
const create = () =>
  createStoredValue<Value>(KEY, (stored) => ({ a: 0, b: 0, ...(stored as Partial<Value>) }));

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("createStoredValue", () => {
  it("바꾼 값을 저장하고 읽는다. 읽기만 해서는 저장하지 않는다", () => {
    const store = create();
    expect(store.current()).toEqual({ value: { a: 0, b: 0 }, saved: true });
    expect(localStorage.getItem(KEY)).toBeNull();
    store.update((v) => ({ ...v, a: 1 }));
    expect(JSON.parse(localStorage.getItem(KEY)!)).toEqual({ a: 1, b: 0 });
    expect(create().current().value).toEqual({ a: 1, b: 0 });
    expect(store.current()).toBe(store.current());
  });

  it("다른 탭에서 바꾼 것을 남기고 바뀐 것만 고친다", () => {
    const store = create();
    const notify = vi.fn();
    const unsubscribe = store.subscribe(notify);
    expect(store.current().value.a).toBe(0);
    localStorage.setItem(KEY, JSON.stringify({ a: 1 })); // 다른 탭
    window.dispatchEvent(new StorageEvent("storage", { key: KEY }));
    expect(notify).toHaveBeenCalledTimes(1);

    store.update((v) => ({ ...v, b: 2 }));
    expect(notify).toHaveBeenCalledTimes(2);
    expect(store.current().value).toEqual({ a: 1, b: 2 });

    unsubscribe();
    store.update((v) => v);
    window.dispatchEvent(new StorageEvent("storage", { key: KEY }));
    expect(notify).toHaveBeenCalledTimes(2);
  });

  it("값이 깨졌으면 기본값", () => {
    localStorage.setItem(KEY, "{깨짐");
    expect(create().current().value).toEqual({ a: 0, b: 0 });
  });

  it("저장소가 막히면 이 탭에서만 쓰고, 저장할 수 있게 되면 저장소를 따른다", () => {
    const store = create();
    const blocked = () => {
      throw new DOMException("막힘", "SecurityError");
    };
    vi.stubGlobal("localStorage", { getItem: blocked, setItem: blocked });
    store.update((v) => ({ ...v, a: 1 }));
    expect(store.current()).toEqual({ value: { a: 1, b: 0 }, saved: false });

    vi.unstubAllGlobals();
    store.update((v) => v);
    expect(store.current()).toEqual({ value: { a: 1, b: 0 }, saved: true });
    localStorage.clear();
    expect(store.current().value).toEqual({ a: 0, b: 0 });
  });

  it("저장하지 못한 동안 다른 탭에서 바꾼 것을 지우지 않는다", () => {
    const store = create();
    vi.stubGlobal("localStorage", {
      getItem: () => null,
      setItem: () => {
        throw new DOMException("가득 참", "QuotaExceededError");
      },
    });
    store.update((v) => ({ ...v, a: 1 }));
    vi.unstubAllGlobals();
    localStorage.setItem(KEY, JSON.stringify({ a: 0, b: 2 })); // 다른 탭
    expect(store.current()).toEqual({ value: { a: 1, b: 2 }, saved: false });
    store.update((v) => v);
    expect(JSON.parse(localStorage.getItem(KEY)!)).toEqual({ a: 1, b: 2 });
  });
});
