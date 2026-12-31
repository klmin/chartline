import { ApiError } from "@/lib/api/client";
import { rebase, type Shape, textOf, unlike } from "@/lib/rebase";
import { createStoredValue } from "@/lib/stored-value";

/** 서버의 값과 번호. 저장한 적이 없으면 null 과 0 */
export type Remote = { value: unknown; version: number };
/** conflict 면 다른 기기가 먼저 바꿔 저장하지 않았고, 함께 온 것은 지금 서버의 값이다 */
export type Put = (
  kind: string,
  value: unknown,
  version: number,
) => Promise<Remote & { conflict: boolean }>;

type Base<T> = { value: T; version: number };

const named = (label: string, names: readonly string[]) =>
  `${label} ${names.slice(0, 5).join(", ")}${names.length > 5 ? ` 외 ${names.length - 5}개` : ""}`;

/**
 * 계정과 맞추는 값 하나. 브라우저의 사본(store) 옆에 서버와 마지막으로 같았던 값(base)을 함께 저장한다.
 * 상태는 이 둘뿐이다. 둘이 다르면 아직 보내지 못한 것이 있다는 뜻이라, 새로 고치거나 탭을 닫아도 무엇을 바꿨는지 안다
 */
export function createSyncedValue<T, E extends string | object>({
  kind,
  label,
  store,
  shape,
}: {
  kind: string;
  label: string;
  store: ReturnType<typeof createStoredValue<T>>;
  shape: Shape<T, E>;
}) {
  const bases = createStoredValue<Base<T>>(`chartline.synced.${kind}`, (stored) => {
    const { value, version } = Object(stored);
    return { value: shape.parse(value), version: Number.isInteger(version) ? version : 0 };
  });
  /** 브라우저에 저장하지 못하는 동안 이 탭의 사본과 짝인 base. seen 은 그때 저장되어 있던 사본이다 */
  let held: { base: Base<T>; seen: string } | undefined;
  let refused: string | undefined;
  let writing = false;

  const text = (value: T) => textOf(shape, value);
  const mine = () => store.current().value;
  const base = () => held?.base ?? bases.current().value;
  const unsent = () => text(mine()) !== text(base().value);

  const quietly = (work: () => void) => {
    writing = true;
    work();
    writing = false;
  };
  /** 사본을 먼저 쓴다. 그 사이에 멈춰도 받은 것을 한 번 더 얹을 뿐이다. 하나라도 못 쓰면 둘 다 이 탭에 둔다 */
  const put = (value: T, next: Base<T>) =>
    quietly(() => {
      if (store.save(value) && bases.save(next)) {
        held = undefined;
      } else {
        store.hold(value);
        held = { base: next, seen: text(store.stored()) };
      }
    });

  const merge = (from: T, theirs: T, next: Base<T>): string[] => {
    const { value, both, dropped } = rebase(shape, from, mine(), theirs);
    put(value, next);
    return [
      ...both.map((clash) => `다른 기기에서도 고쳐 이 기기의 것을 남겼습니다. ${label} ${clash}`),
      ...(dropped.length > 0 ? [`자리가 없어 넣지 못했습니다: ${named(label, dropped)}`] : []),
    ];
  };

  /** 저장하지 못한 것을 다시 저장해 본다. 그동안 다른 탭이 저장한 것이 있으면 합친다 */
  const settle = (): string[] => {
    if (!held) return [];
    const [copy, stored] = [store.stored(), bases.current().value];
    if (text(copy) === held.seen) {
      put(mine(), held.base);
      return [];
    }
    const newer = stored.version > held.base.version ? stored : held.base;
    const theirs = rebase(shape, stored.value, copy, newer.value).value;
    return merge(held.base.value, theirs, newer);
  };

  const take = (from: T, { value, version }: Remote) => {
    const server = shape.parse(value);
    return merge(from, server, { value: server, version });
  };

  /** 서버의 값을 받아 보내지 못한 것을 그 위에 얹는다. 사람이 확인할 것을 돌려준다 */
  const receive = (remote: Remote): string[] => {
    const texts = settle();
    const { value, version } = base();
    // 지우고 다시 만들면 번호가 겹칠 수 있어 내용도 본다
    if (remote.version === version && text(shape.parse(remote.value)) === text(value)) return texts;
    return [...texts, ...take(value, remote)];
  };

  const send = async (request: Put): Promise<string[]> => {
    const texts = settle();
    const value = mine();
    const { version, value: before } = base();
    try {
      const { conflict, ...remote } = await request(kind, value, version);
      return [...texts, ...take(conflict ? before : value, remote)]; // 보내는 동안 바꾼 것은 남는다
    } catch (error) {
      const status = error instanceof ApiError ? error.status : 0;
      if (status >= 400 && status < 500 && ![401, 408, 429].includes(status)) refused = text(value);
      throw error;
    }
  };

  const clear = () =>
    quietly(() => {
      store.clear();
      bases.clear();
      held = refused = undefined;
    });

  return {
    kind,
    label,
    unsent,
    /** 서버가 거절한 값 그대로다. 다시 보내도 같다 */
    refused: () => refused !== undefined && refused === text(mine()),
    receive,
    send,
    clear,
    /** 서버에 없거나 다르게 있는 것이 브라우저에 있는지 */
    differs: ({ value }: Remote) => unlike(shape, shape.parse(value), mine()).length > 0,
    /** 지금 사본을 떼어 두고, 새로 받은 사본에 합치는 함수를 준다. 계정의 것이 남는다 */
    detach: () => {
      const own = mine();
      return (): string[] => {
        put(shape.merge(mine(), own), base());
        const left = unlike(shape, mine(), own);
        return left.length > 0
          ? [`계정에 다르게 있거나 자리가 없어 합치지 않았습니다: ${named(label, left)}`]
          : [];
      };
    },
    /** 사본을 비운 뒤에도 따로 둘 것과 되살리기 */
    pack: () => ({ value: mine(), base: base() }),
    unpack: (packed: unknown) => {
      const { value, base: from } = Object(packed);
      const { value: old, version } = Object(from);
      put(shape.parse(value), { value: shape.parse(old), version: Number(version) || 0 });
    },
    subscribe: (changed: (elsewhere: boolean) => void) =>
      store.subscribe((event) => {
        if (writing) return;
        if (!event && !held && !store.current().saved) put(mine(), base());
        changed(event !== undefined);
      }),
  };
}

export type SyncedValue = ReturnType<typeof createSyncedValue<unknown, string>>;
