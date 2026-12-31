import { copyOwner, unsentOf } from "@/lib/account-copy";
import type { createAccountStatus } from "@/lib/account-status";
import type { AccountApi } from "@/lib/api/account";
import { ApiError } from "@/lib/api/client";
import type { SyncedValue } from "@/lib/synced-value";

const TYPING_MS = 800; // 메모를 적는 동안 글자마다 보내지 않는다
const OTHER_TAB_MS = 5_000; // 바꾼 탭이 보낸다. 그 탭이 닫혔을 때를 위해 확인만 한다
const RETRY_MS = { first: 2_000, max: 60_000 };
const FRESH_MS = 3_000; // 창에 돌아오면 focus 와 visibilitychange 가 함께 온다
const TRIES = 5; // 다른 기기와 잇달아 부딪힐 때

/** 로그인이 끝났거나 다른 사람으로 바뀌었다 */
class NotMine extends Error {}

let tail: Promise<unknown> = Promise.resolve();
/** 여러 탭에서 한 번에 하나만. 잠금이 없는 브라우저에서는 이 탭 안에서만 지킨다 */
function oneAtATime<T>(work: () => Promise<T>): Promise<T> {
  if (globalThis.navigator?.locks)
    return navigator.locks.request("chartline.account", work) as Promise<T>;
  const done = tail.then(work, work);
  tail = done.catch(() => {});
  return done;
}

/** 로그인한 사람의 것을 서버와 맞춘다. 화면은 늘 브라우저의 사본을 읽고 쓴다(ADR 0038) */
export function createSync({
  userId,
  values,
  api,
  whoami,
  status,
}: {
  userId: string;
  values: readonly SyncedValue[];
  api: AccountApi;
  /** 지금 쿠키로 로그인한 사람. 다른 탭에서 바뀌었을 수 있어 주고받을 때 확인한다. 저장할 때는 서버도 확인한다 */
  whoami: () => Promise<string | null>;
  status: ReturnType<typeof createAccountStatus>;
}) {
  let stopped = true;
  let stale = true;
  let freshAt = -Infinity;
  let failures = 0;
  let joining: boolean | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;

  const isMine = () => copyOwner.current().value === userId;
  const unsent = () => (isMine() ? values.filter((value) => value.unsent()) : []);
  const tellAll = (texts: readonly string[]) => texts.forEach(status.tell);

  const plan = (ms: number) => {
    if (stopped) return;
    clearTimeout(timer);
    timer = setTimeout(() => {
      timer = undefined;
      void run();
    }, ms);
  };
  const refresh = () => {
    if (Date.now() - freshAt < FRESH_MS) return;
    stale = true;
    plan(0);
  };

  const check = async () => {
    if ((await whoami()) !== userId || stopped) throw new NotMine();
  };

  /** 사본을 비우기 전에 떼어 둘, 보내지 못한 것 */
  const packUnsent = () => {
    const left = values.filter((value) => value.unsent());
    if (left.length === 0) return undefined;
    return Object.fromEntries(left.map((value) => [value.kind, value.pack()]));
  };

  /** 사본을 이 사람의 것으로 바꾼다. 합칠지 물어야 하면 false */
  const takeOver = (data: Awaited<ReturnType<AccountApi["data"]>>): boolean => {
    const previous = copyOwner.current().value;
    const written = previous === null && values.some((value) => value.differs(data[value.kind]!));
    if (written && joining === undefined) return false;
    const joins = written && joining ? values.map((value) => value.detach()) : [];
    const left = previous === null ? undefined : packUnsent();

    values.forEach((value) => value.clear());
    copyOwner.update(() => userId);
    if (previous !== null && left) {
      unsentOf(previous).update(() => left);
      status.tell(
        "이 브라우저를 쓰던 다른 계정에 저장하지 못한 것이 있어 따로 두었습니다. 그 계정으로 로그인하면 이어서 저장합니다.",
      );
    }
    const kept = unsentOf(userId);
    for (const value of values) {
      const own = kept.current().value[value.kind];
      if (own) value.unpack(own);
      tellAll(value.receive(data[value.kind]!));
    }
    kept.clear();
    if (joins.length > 0) {
      status.tell("이 브라우저에 적어 둔 것을 계정에 합쳤습니다.");
      tellAll(joins.flatMap((join) => join()));
    }
    return true;
  };

  const push = async (value: SyncedValue) => {
    for (let i = 0; value.unsent() && !value.refused(); i++) {
      if (i === TRIES) throw new ApiError(409, "다른 기기와 계속 부딪힌다");
      try {
        tellAll(await value.send((...args) => api.put(userId, ...args)));
      } catch (error) {
        if (!value.refused()) throw error;
      }
      if (stopped) throw new NotMine();
    }
  };

  const work = async () => {
    if (stopped) return;
    await check();
    if (stale || !isMine()) {
      const data = await api.data();
      await check();
      if (isMine()) values.forEach((value) => tellAll(value.receive(data[value.kind]!)));
      else if (!takeOver(data)) return status.set({ asking: true });
      stale = false;
      freshAt = Date.now();
    }
    joining = undefined; // 다른 탭의 답이 먼저였으면 버린다
    status.set({ asking: false });
    for (const value of values) await push(value);
  };

  const describe = () => {
    const waiting = unsent();
    const refused = waiting.filter((value) => value.refused());
    if (refused.length > 0)
      return `서버가 받지 않아 계정에 저장하지 못했습니다: ${refused.map(({ label }) => label).join(", ")}. 이 브라우저에는 남아 있습니다. 너무 길거나 많은 것을 고치면 다시 저장합니다.`;
    if (failures > 0 && waiting.length > 0)
      return "계정에 아직 저장하지 못한 것이 있습니다. 이 브라우저에 두고 다시 보냅니다.";
    if (failures > 0 && status.current().asking)
      return "계정에 연결하지 못했습니다. 이 브라우저의 것은 그대로 있고, 다시 시도하고 있습니다.";
    return null;
  };

  const run = async () => {
    try {
      await oneAtATime(work);
      failures = 0;
    } catch (error) {
      if (error instanceof NotMine || stopped) return;
      // 로그인이 끝났거나 바뀌었으면 다시 보내지 않는다. 물어보면 화면도 바로 안다
      const ended = error instanceof ApiError && error.status === 401;
      if (ended && (await whoami().catch(() => userId)) !== userId) return;
      failures += 1;
      plan(Math.min(RETRY_MS.first * 2 ** (failures - 1), RETRY_MS.max));
    }
    if (!stopped) status.set({ stuck: describe(), syncing: failures === 0 && isMine() });
  };

  const start = () => {
    stopped = false;
    stale = true;
    let seen = copyOwner.current().value;
    const onOwner = () => {
      const now = copyOwner.current().value;
      if (now !== seen) plan(0); // 다른 탭에서 합칠지 골랐거나 로그아웃했다
      seen = now;
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible") refresh();
      else if (unsent().length > 0) plan(0); // 닫을지도 모르니 기다리지 않는다
    };
    const stops = [
      copyOwner.subscribe(onOwner),
      ...values.map((value) =>
        value.subscribe((elsewhere) => {
          if (!elsewhere) plan(TYPING_MS);
          else if (!timer && unsent().length > 0) plan(OTHER_TAB_MS);
        }),
      ),
    ];
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("focus", refresh);
    window.addEventListener("online", refresh);
    plan(0);
    return () => {
      stopped = true;
      clearTimeout(timer);
      stops.forEach((stop) => stop());
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("focus", refresh);
      window.removeEventListener("online", refresh);
      status.set({ asking: false, syncing: null, stuck: null });
    };
  };

  return {
    start,
    /** 브라우저에 적어 둔 것을 계정에 합칠지(true), 지우고 계정의 것만 쓸지(false) */
    answer: (join: boolean) => {
      joining = join;
      plan(0);
    },
    /** 남은 것을 보내 보고, 모두 보냈는지 답한다 */
    flush: async () => {
      if (unsent().length > 0) await run();
      return unsent().length === 0;
    },
    /**
     * 로그아웃하거나 지운다. 요청이 되면 사본을 비운다. 다른 탭이 빈 사본을 서버로 보내지 않게 잠그고 주인부터 지운다.
     * keep 이면 그사이 다른 탭에서 적은 것을 다시 로그인할 때까지 따로 둔다
     */
    leave: <T>(request: () => Promise<T>, keep: boolean): Promise<T> =>
      oneAtATime(async () => {
        const result = await request();
        stopped = true;
        clearTimeout(timer);
        if (isMine()) {
          const left = keep ? packUnsent() : undefined;
          copyOwner.clear();
          values.forEach((value) => value.clear());
          if (left) unsentOf(userId).update(() => left);
        }
        return result;
      }),
  };
}

export type Sync = ReturnType<typeof createSync>;
