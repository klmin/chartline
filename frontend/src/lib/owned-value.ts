import { createStoredValue, type Stored } from "@/lib/stored-value";

/** 계정에 저장하는 값의 사본. localStorage 의 한 키에 한 번에 쓴다 */
export type Copy<T> = {
  value: T;
  /** 서버와 마지막으로 같았던 값과 그 번호. 저장한 적이 없으면 0 */
  base: { value: T; version: number };
  /** 보냈지만 답을 확인하지 못한 값 */
  pending?: T;
};

type Held<T> = { copy: Copy<T>; seen: string | null };
/** 다른 탭에 알리는 것. 새로 연 탭은 null 을 보내 묻는다 */
type Shared<T> = { owner: string; memory?: Held<T> } | null;

/** 화면이 누구의 사본을 보여 주는지(user.id). null 이면 로그인하지 않고 적은 것을 보여 준다 */
export const copyOwner = createStoredValue("chartline.account", (stored) =>
  typeof stored === "string" && stored ? stored : null,
);

/**
 * 로그인하면 계정에도 저장하는 값. 로그인하지 않은 동안은 createStoredValue 그대로다.
 * 로그인하면 사람마다 다른 키의 사본을 쓴다. 사본의 주인이 키에 있어 다른 사람의 것과 섞일 수 없다
 */
export function createOwnedValue<T>(key: string, parse: (stored: unknown) => T) {
  const local = createStoredValue(key, parse);
  /** 브라우저에 쓰지 못한 사본. 탭끼리 알려 함께 쓴다. seen 은 그때 브라우저에 있던 글이고, 바뀌었으면 누가 새로 쓴 것이다 */
  const held = new Map<string, Held<T>>();
  let cache: { owner: string; text: string | null; copy: Copy<T> } | undefined;
  let shown: { copy: Copy<T>; current: Stored<T> } | undefined;
  const views = new Set<() => void>();
  const edits = new Set<() => void>();

  const keyOf = (owner: string) => `${key}.${owner}`;
  const textOf = (owner: string) => {
    try {
      return localStorage.getItem(keyOf(owner));
    } catch {
      return null;
    }
  };
  const parseCopy = (text: string | null): Copy<T> => {
    let stored: Record<string, unknown> = {};
    try {
      stored = Object(JSON.parse(text ?? "null"));
    } catch {
      // 깨졌으면 없는 것으로 보고 서버에서 다시 받는다
    }
    const { value, version } = Object(stored.base);
    return {
      value: parse(stored.value),
      base: { value: parse(value), version: Number.isInteger(version) ? version : 0 },
      ...(stored.pending !== undefined && { pending: parse(stored.pending) }),
    };
  };

  const heldOf = (owner: string) => {
    if (held.has(owner) && held.get(owner)!.seen !== textOf(owner)) held.delete(owner);
    return held.get(owner);
  };
  const copyOf = (owner: string): Copy<T> => {
    const memory = heldOf(owner);
    if (memory) return memory.copy;
    const text = textOf(owner);
    if (cache?.owner !== owner || cache.text !== text)
      cache = { owner, text, copy: parseCopy(text) };
    return cache.copy;
  };

  const channel = globalThis.window?.BroadcastChannel ? new BroadcastChannel(key) : undefined;
  const share = (owner: string) => channel?.postMessage({ owner, memory: held.get(owner) });
  channel?.addEventListener("message", ({ data }: MessageEvent<Shared<T>>) => {
    if (!data) return held.forEach((_, owner) => share(owner)); // 새로 연 탭이 물었다
    if (data.memory) held.set(data.owner, data.memory);
    else held.delete(data.owner);
    views.forEach((notify) => notify());
  });
  channel?.postMessage(null);

  /** 한 번에 쓴다. 쓰지 못하면 통째로 메모리에 둔다. copy 가 없으면 지운다 */
  const save = (owner: string, copy?: Copy<T>): void => {
    const seen = textOf(owner);
    const was = held.delete(owner);
    try {
      if (copy) localStorage.setItem(keyOf(owner), JSON.stringify(copy));
      else localStorage.removeItem(keyOf(owner));
    } catch {
      if (copy) held.set(owner, { copy, seen }); // 막혔거나 가득 찼다
    }
    if (was || held.has(owner)) share(owner);
    views.forEach((notify) => notify());
  };

  return {
    /** 바뀌지 않았으면 같은 객체를 준다 */
    current: (): Stored<T> => {
      const owner = copyOwner.current().value;
      if (owner === null) return local.current();
      const copy = copyOf(owner);
      const saved = !heldOf(owner);
      if (shown?.copy !== copy || shown.current.saved !== saved)
        shown = { copy, current: { value: copy.value, saved } };
      return shown.current;
    },
    update: (change: (value: T) => T): void => {
      const owner = copyOwner.current().value;
      if (owner === null) return local.update(change);
      const copy = copyOf(owner);
      save(owner, { ...copy, value: change(copy.value) });
      edits.forEach((notify) => notify());
    },
    /** 이 탭과 다른 탭(storage 이벤트)에서 바뀌거나 보여 줄 사람이 바뀌면 알린다 */
    subscribe: (notify: () => void) => {
      const stops = [local.subscribe(notify), copyOwner.subscribe(notify)];
      views.add(notify);
      return () => {
        stops.forEach((stop) => stop());
        views.delete(notify);
      };
    },

    /** 로그인하지 않고 적은 것 */
    local,
    copyOf,
    save,
    /** 브라우저에 쓰지 못한 사본의 주인들 */
    heldOwners: () => [...held.keys()].filter(heldOf),
    /** 이 탭에서 사본을 고치면 알린다 */
    onEdit: (notify: () => void) => {
      edits.add(notify);
      return () => {
        edits.delete(notify);
      };
    },
  };
}
