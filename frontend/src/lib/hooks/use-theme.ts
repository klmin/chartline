import { useSyncExternalStore } from "react";

import { type Theme, themeChoice } from "@/lib/theme";

const systemDark = () => window.matchMedia("(prefers-color-scheme: dark)");

function subscribeSystem(notify: () => void) {
  const query = systemDark();
  query.addEventListener("change", notify);
  return () => query.removeEventListener("change", notify);
}

/** 지금 화면. 고른 것이 없으면 운영체제 설정이다. 서버에서 그릴 때는 알 수 없어 light 다 */
export function useTheme(): Theme {
  const choice = useSyncExternalStore(
    themeChoice.subscribe,
    () => themeChoice.current().value,
    () => null,
  );
  const dark = useSyncExternalStore(
    subscribeSystem,
    () => systemDark().matches,
    () => false,
  );
  return choice ?? (dark ? "dark" : "light");
}
