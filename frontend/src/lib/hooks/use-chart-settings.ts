import { useSyncExternalStore } from "react";

import {
  currentSettings,
  DEFAULT_SETTINGS,
  subscribeSettings,
  updateSettings,
} from "@/lib/chart-settings";

/** 브라우저에 기억하는 차트 화면 설정. 서버에서 그릴 때(next dev)는 기본값이다 */
export function useChartSettings() {
  const settings = useSyncExternalStore(subscribeSettings, currentSettings, () => DEFAULT_SETTINGS);
  return [settings, updateSettings] as const;
}
