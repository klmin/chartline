/** saved 가 false 면 브라우저에 저장하지 못해 이 탭에서만 쓰는 값이다 */
export type Stored<T> = { value: T; saved: boolean };

/** 다른 탭에서 바뀌었으면 이벤트가 온다 */
type Listener = (event?: StorageEvent) => void;

/** localStorage 에 JSON 으로 두는 값 하나. 여러 탭이 함께 쓴다(useSyncExternalStore 의 저장소) */
export function createStoredValue<T>(key: string, parse: (stored: unknown) => T) {
  // 저장하지 못한 변경. 이 탭에서만 저장된 값 위에 얹어 쓰고, 다음에 저장할 때 함께 저장한다
  let unsaved: readonly ((value: T) => T)[] = [];
  // 정해 둔 값(hold). 있으면 저장된 값을 보지 않는다
  let held: Stored<T> | undefined;
  let cache: { text: string | null; unsaved: typeof unsaved; current: Stored<T> } | undefined;
  const listeners = new Set<Listener>();

  const storedText = () => {
    try {
      return localStorage.getItem(key);
    } catch {
      return null;
    }
  };
  const parseText = (text: string | null) => {
    try {
      return parse(JSON.parse(text ?? "null"));
    } catch {
      return parse(null);
    }
  };

  /** 바뀌지 않았으면 같은 객체를 준다. 저장소가 막혔거나 값이 깨졌으면 parse(null) */
  const current = (): Stored<T> => {
    if (held) return held;
    const text = storedText();
    if (!cache || cache.text !== text || cache.unsaved !== unsaved) {
      const value = unsaved.reduce((v, change) => change(v), parseText(text));
      cache = { text, unsaved, current: { value, saved: unsaved.length === 0 } };
    }
    return cache.current;
  };

  /** 저장된 최신 값에서 바뀐 것만 고쳐 저장한다 — 다른 탭에서 바꾼 것을 지우지 않는다 */
  const update = (change: (value: T) => T): void => {
    if (held) return hold(change(held.value));
    try {
      localStorage.setItem(key, JSON.stringify(change(current().value)));
      unsaved = [];
    } catch {
      unsaved = [...unsaved, change]; // 막혔거나 가득 찼다. 저장하지 못해도 화면에는 적용한다
    }
    listeners.forEach((notify) => notify());
  };

  /** 저장된 값. 이 탭에만 있는 것은 넣지 않는다 */
  const stored = (): T => parseText(storedText());

  /** 이 값으로 바꿔 저장한다. 저장하지 못하면 아무것도 바꾸지 않고 false */
  const save = (value: T): boolean => {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      return false;
    }
    unsaved = [];
    held = undefined;
    listeners.forEach((notify) => notify());
    return true;
  };

  /** 다음 save 까지 이 탭에서는 저장된 값과 상관없이 이 값을 쓴다 */
  const hold = (value: T): void => {
    held = { value, saved: false };
    listeners.forEach((notify) => notify());
  };

  /** 저장한 적이 없는 것으로 되돌린다 */
  const clear = (): void => {
    unsaved = [];
    held = undefined;
    try {
      localStorage.removeItem(key);
    } catch {
      // 막혔으면 저장된 것도 없다
    }
    listeners.forEach((notify) => notify());
  };

  /** 이 탭과 다른 탭(storage 이벤트)에서 바뀌면 알린다 */
  const subscribe = (notify: Listener) => {
    listeners.add(notify);
    window.addEventListener("storage", notify);
    return () => {
      listeners.delete(notify);
      window.removeEventListener("storage", notify);
    };
  };

  return { current, stored, update, save, hold, clear, subscribe };
}
