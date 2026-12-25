import { useSyncExternalStore } from "react";

import { chartSettings, DEFAULT_SETTINGS } from "@/lib/chart-settings";

const SERVER = { value: DEFAULT_SETTINGS, saved: true };

/** 브라우저에 기억하는 차트 화면 설정. 서버에서 그릴 때(next dev)는 기본값이다 */
export function useChartSettings() {
  const { value } = useSyncExternalStore(
    chartSettings.subscribe,
    chartSettings.current,
    () => SERVER,
  );
  return [value, chartSettings.update] as const;
}
