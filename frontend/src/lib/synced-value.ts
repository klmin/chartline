import { ApiError } from "@/lib/api/client";
import { clashes, rebase, type Shape, textOf, unlike } from "@/lib/rebase";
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
type Change<T> = (value: T) => T;

const named = (label: string, names: readonly string[]) =>
  `${label} ${names.slice(0, 5).join(", ")}${names.length > 5 ? ` 외 ${names.length - 5}개` : ""}`;

/**
 * 계정과 맞추는 값 하나. 브라우저의 사본(store) 옆에 서버와 마지막으로 같았던 값(base)을 함께 저장한다.
 * 둘이 다르면 아직 보내지 못한 것이 있다는 뜻이라, 새로 고치거나 탭을 닫아도 무엇을 바꿨는지 안다
 */
export function createSyncedValue<T, E>({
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
  /** 사본을 저장하지 못하는 동안의 base. 저장하면 다음에 열 때 옛 사본과 견주어 남의 변경을 되돌린다 */
  let unsavedBase: Base<T> | undefined;
  /** version 의 값에서 이 탭이 바꾼 것. 더 산 수량처럼 다른 기기의 변경과 더해야 하는 것이 있어 함수로 다시 얹는다 */
  let log: { version: number; changes: readonly Change<T>[] } | undefined;
  /** 보냈지만 답을 받지 못한 값. 서버에 들어갔을 수도 있다 */
  let sent: string | undefined;
  let refused: string | undefined;
  let writing = false;

  const text = (value: T) => textOf(shape, value);
  const mine = () => store.current().value;
  const base = () => unsavedBase ?? bases.current().value;

  const write = (change: Change<T>) => {
    writing = true;
    store.update(change);
    writing = false;
  };
  /** 사본을 먼저 쓴다. 그 사이에 멈춰도 받은 것을 한 번 더 얹을 뿐이다 */
  const setBase = (next: Base<T>) => {
    unsavedBase = store.current().saved ? undefined : next;
    if (!unsavedBase) bases.update(() => next);
  };

  const unsent = () => text(mine()) !== text(base().value);

  /** 보내지 못한 것이 모두 이 탭의 변경이면 함수로, 아니면(새로 고침, 다른 탭) 바뀐 항목만 얹는다 */
  const onto = (server: T): T => {
    const { value, version } = base();
    const replay = (from: T) => log!.changes.reduce((v, change) => change(v), from);
    if (log?.version === version && text(replay(value)) === text(mine())) return replay(server);
    log = undefined;
    return rebase(shape, value, mine(), server);
  };

  /** 서버의 값을 받아 보내지 못한 것을 그 위에 얹는다. 사람이 확인할 것을 돌려준다 */
  const receive = ({ value, version }: Remote): string[] => {
    const before = base();
    if (version === before.version) return [];
    const server = shape.parse(value);
    const own = mine();
    const arrived = sent === text(server); // 답만 받지 못했고 저장은 됐다
    const next = arrived ? own : onto(server);
    if (text(next) !== text(own)) write(() => next);
    setBase({ value: server, version });
    log = log && !arrived ? { ...log, version } : undefined;
    sent = undefined;
    if (arrived) return [];
    const { both, dropped } = clashes(shape, before.value, own, server, next);
    return [
      ...(both.length > 0
        ? [`다른 기기에서도 고친 것이 있습니다. 맞는지 확인하세요: ${named(label, both)}`]
        : []),
      ...(dropped.length > 0 ? [`자리가 없어 넣지 못했습니다: ${named(label, dropped)}`] : []),
    ];
  };

  const send = async (put: Put): Promise<string[]> => {
    const value = mine();
    const { version } = base();
    const count = log?.version === version ? log.changes.length : 0;
    try {
      const { conflict, ...remote } = await put(kind, value, version);
      // 다른 기기에서 데이터를 지웠다. 그 위에 다시 얹어 되살리지 않는다. 로그인도 함께 끝났다
      if (conflict && remote.version === 0 && version > 0)
        throw new ApiError(401, "계정의 데이터를 지웠다");
      if (conflict) return receive(remote);
      setBase({ value, version: remote.version });
      // 보내는 동안 바꾼 것은 남는다
      log =
        log?.version === version
          ? { version: remote.version, changes: log.changes.slice(count) }
          : undefined;
      sent = undefined;
    } catch (error) {
      if (error instanceof ApiError && error.status > 0 && error.status < 500) {
        if (![401, 408, 429].includes(error.status)) refused = text(value);
      } else {
        // 서버에 들어갔을 수도 있다. 함수로 다시 얹으면 두 번 더한다
        sent = text(value);
        log = undefined;
      }
      throw error;
    }
    return [];
  };

  const clear = () => {
    store.clear();
    bases.clear();
    unsavedBase = log = sent = refused = undefined;
  };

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
        store.update((now) => shape.merge(now, own));
        const left = unlike(shape, mine(), own);
        return left.length > 0
          ? [`계정에 다르게 있거나 자리가 없어 합치지 않았습니다: ${named(label, left)}`]
          : [];
      };
    },
    /** 다른 사람이 로그인하는 동안 따로 둘 것과 되살리기 */
    pack: () => ({ value: mine(), base: base() }),
    unpack: (packed: unknown) => {
      const { value, base: from } = Object(packed);
      const { value: old, version } = Object(from);
      write(() => shape.parse(value));
      setBase({ value: shape.parse(old), version: Number(version) || 0 });
    },
    subscribe: (changed: (elsewhere: boolean) => void) =>
      store.subscribe((cause) => {
        if (writing || !cause) return;
        if (typeof cause === "function") {
          const { version } = base();
          const changes = log?.version === version ? log.changes : [];
          log = { version, changes: [...changes, cause] };
        }
        changed(typeof cause !== "function");
      }),
  };
}

export type SyncedValue = ReturnType<typeof createSyncedValue<unknown, unknown>>;
