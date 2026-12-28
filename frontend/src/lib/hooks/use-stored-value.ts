import { useSyncExternalStore } from "react";

import type { createStoredValue, Stored } from "@/lib/stored-value";

const SERVER = { value: null, saved: true };

/** 브라우저에 저장한 값. 서버에서 그린 화면(정적 HTML)에서는 아직 몰라 null 이다 */
export function useStoredValue<T>(
  store: Pick<ReturnType<typeof createStoredValue<T>>, "subscribe" | "current">,
): Stored<T | null> {
  return useSyncExternalStore<Stored<T | null>>(store.subscribe, store.current, () => SERVER);
}
