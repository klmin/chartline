import { ApiError } from "@/lib/api/client";
import type { createOwnedValue } from "@/lib/owned-value";
import { rebase, type Shape, textOf, unlike } from "@/lib/rebase";

/** 서버의 값과 번호. 저장한 적이 없으면 null 과 0 */
export type Remote = { value: unknown; version: number };
/** conflict 면 다른 기기가 먼저 바꿔 저장하지 않았고, 함께 온 것은 지금 서버의 값이다 */
export type Put = (
  kind: string,
  value: unknown,
  version: number,
) => Promise<Remote & { conflict: boolean }>;

const named = (label: string, names: readonly string[]) =>
  `${label} ${names.slice(0, 5).join(", ")}${names.length > 5 ? ` 외 ${names.length - 5}개` : ""}`;

/** 한 사람의 사본을 서버와 맞춘다. 무엇을 바꿨는지는 사본(Copy) 하나로 알아, 새로 고치거나 탭을 닫아도 이어서 한다 */
export function createSyncedValue<T, E extends string | object>({
  kind,
  label,
  store,
  shape,
}: {
  kind: string;
  label: string;
  store: ReturnType<typeof createOwnedValue<T>>;
  shape: Shape<T, E>;
}) {
  let refused: string | undefined;
  const text = (value: T) => textOf(shape, value);

  /** 서버의 값을 받아 보내지 못한 것을 그 위에 얹고, 사람이 확인할 것을 돌려준다. known 은 물어보기 전에 알던 번호다 */
  const receive = (owner: string, remote: Remote, known: number, sent?: T): string[] => {
    const { value: mine, base, pending } = store.copyOf(owner);
    const { version } = remote;
    // 묻는 동안 다른 탭이 더 나중 것을 받았거나 사본을 치웠다. 그대로인데 작아진 것은 지우고 다시 만든 것이다
    if (base.version < known || (known < base.version && version < base.version)) return [];
    const theirs = shape.parse(remote.value);
    if (version === base.version && text(theirs) === text(base.value) && pending === undefined)
      return [];
    const from = sent ?? base.value;
    const { value, both, dropped } = rebase(shape, from, mine, theirs, pending);
    store.save(owner, { value, base: { value: theirs, version } });
    return [
      ...both.map((clash) => `다른 기기에서도 고쳐 이 기기의 것을 남겼습니다. ${label} ${clash}`),
      ...(dropped.length > 0 ? [`자리가 없어 넣지 못했습니다: ${named(label, dropped)}`] : []),
    ];
  };

  const isUnsure = (owner: string) => store.copyOf(owner).pending !== undefined;

  const send = async (owner: string, request: Put): Promise<string[]> => {
    const copy = store.copyOf(owner);
    const { value, base } = copy;
    store.save(owner, { ...copy, pending: value });
    try {
      const { conflict, ...remote } = await request(kind, value, base.version);
      if (!isUnsure(owner)) return []; // 기다리는 동안 다른 탭이 답을 받았거나 사본을 지웠다
      return receive(owner, remote, base.version, conflict ? undefined : value);
    } catch (error) {
      const status = error instanceof ApiError ? error.status : 0;
      if (status >= 400 && status < 500 && status !== 408 && isUnsure(owner)) {
        store.save(owner, { ...store.copyOf(owner), pending: undefined }); // 저장하지 않았다는 답이다
        if (status !== 401 && status !== 429) refused = text(value);
      }
      throw error;
    }
  };

  const isUnsent = (owner: string) => {
    const { value, base } = store.copyOf(owner);
    return isUnsure(owner) || text(value) !== text(base.value);
  };

  return {
    kind,
    label,
    isUnsent,
    /** 보냈지만 저장됐는지 모른다. 다시 보내기 전에 서버의 값을 받아야 안다 */
    isUnsure,
    /** 서버가 거절한 값 그대로다. 다시 보내도 같다 */
    isRefused: (owner: string) =>
      refused !== undefined && refused === text(store.copyOf(owner).value),
    heldOwners: store.heldOwners,
    versionOf: (owner: string) => store.copyOf(owner).base.version,
    receive: (owner: string, remote: Remote, known: number) => receive(owner, remote, known),
    send,
    remove: (owner: string) => store.save(owner),
    /** 브라우저에 쓰지 못한 것을 다시 써 본다 */
    rewrite: (owner: string) => {
      if (store.heldOwners().includes(owner)) store.save(owner, store.copyOf(owner));
    },
    /** 보내지 못한 것이 있을 때만 사본을 남기고 true 를 준다 */
    putAway: (owner: string): boolean => {
      const unsent = isUnsent(owner);
      store.save(owner, unsent ? store.copyOf(owner) : undefined);
      return unsent;
    },
    /** 로그인하지 않고 적은 것 가운데 서버에 없거나 다르게 있는 것이 있는지 */
    differs: ({ value }: Remote) =>
      unlike(shape, shape.parse(value), store.local.current().value).length > 0,
    /** 로그인하지 않고 적은 것을 사본에 합친다. 계정의 것이 남는다 */
    join: (owner: string): string[] => {
      const copy = store.copyOf(owner);
      const added = store.local.current().value;
      const value = shape.merge(copy.value, added);
      store.save(owner, { ...copy, value });
      const left = unlike(shape, value, added);
      return left.length > 0
        ? [`계정에 다르게 있거나 자리가 없어 합치지 않았습니다: ${named(label, left)}`]
        : [];
    },
    clearLocal: () => {
      const empty = shape.parse(null);
      if (text(store.local.current().value) !== text(empty)) store.local.update(() => empty);
    },
    onEdit: store.onEdit,
  };
}

export type SyncedValue = ReturnType<typeof createSyncedValue<unknown, string>>;
