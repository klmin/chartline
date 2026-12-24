import { DEFAULT_TOGGLES, type Toggles } from "@/lib/indicators";
import {
  DEFAULT_LINE_TOGGLES,
  LINE_SETS,
  type LineParams,
  type LineSetParams,
  type LineToggles,
} from "@/lib/price-lines";

/** 브라우저에 기억하는 차트 화면 설정. 모든 종목에 함께 쓴다 */
export type ChartSettings = {
  toggles: Toggles;
  lineToggles: LineToggles;
  /** 기본값과 다른 파라미터만 둔다. 서버의 기본값이 바뀌면 나머지는 새 기본값을 따른다 */
  lineParams: LineSetParams;
};

export const DEFAULT_SETTINGS: ChartSettings = {
  toggles: DEFAULT_TOGGLES,
  lineToggles: DEFAULT_LINE_TOGGLES,
  lineParams: {},
};

const STORAGE_KEY = "chartline.chart-settings";

let unsaved: string | null = null; // 저장하지 못한 최신 설정. 이 탭에서만 쓴다
let cache = { text: null as string | null, settings: DEFAULT_SETTINGS };
const listeners = new Set<() => void>();

/** 지금 설정. 저장된 글이 같으면 같은 객체를 준다. 저장소가 막혔거나 값이 깨졌으면 기본값 */
export function currentSettings(): ChartSettings {
  const text = unsaved ?? storedText();
  if (text !== cache.text) cache = { text, settings: parseText(text) };
  return cache.settings;
}

/** 저장된 최신 설정에서 바뀐 것만 고쳐 저장한다 — 다른 탭에서 바꾼 것을 지우지 않는다 */
export function updateSettings(change: (settings: ChartSettings) => ChartSettings): void {
  const text = JSON.stringify(change(currentSettings()));
  try {
    localStorage.setItem(STORAGE_KEY, text);
    unsaved = null;
  } catch {
    unsaved = text; // 막혔거나 가득 찼다. 저장하지 못해도 화면에는 적용한다
  }
  listeners.forEach((notify) => notify());
}

/** 이 탭과 다른 탭(storage 이벤트)에서 바뀌면 알린다 */
export function subscribeSettings(notify: () => void): () => void {
  listeners.add(notify);
  window.addEventListener("storage", notify);
  return () => {
    listeners.delete(notify);
    window.removeEventListener("storage", notify);
  };
}

function storedText(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function parseText(text: string | null): ChartSettings {
  try {
    return parseSettings(JSON.parse(text ?? "null"));
  } catch {
    return DEFAULT_SETTINGS;
  }
}

/** 다른 버전이 남긴 값일 수 있어 아는 항목 중 형식이 맞는 것만 받는다. 파라미터 범위는 서버가 검사한다 */
export function parseSettings(stored: unknown): ChartSettings {
  const { toggles, lineToggles, lineParams } = record(stored);
  const params = record(lineParams);
  return {
    toggles: mergeToggles(DEFAULT_TOGGLES, toggles),
    lineToggles: mergeToggles(DEFAULT_LINE_TOGGLES, lineToggles),
    lineParams: Object.fromEntries(
      LINE_SETS.map(({ key }) => [key, parseParams(params[key])] as const).filter(
        ([, own]) => Object.keys(own).length > 0,
      ),
    ),
  };
}

function record(value: unknown): Record<string, unknown> {
  return typeof value === "object" && value !== null ? (value as Record<string, unknown>) : {};
}

function mergeToggles<T extends Record<string, boolean>>(defaults: T, stored: unknown): T {
  const own = record(stored);
  return Object.fromEntries(
    Object.entries(defaults).map(([key, base]) => {
      const value = own[key];
      return [key, typeof value === "boolean" ? value : base];
    }),
  ) as T;
}

function parseParams(stored: unknown): LineParams {
  return Object.fromEntries(
    Object.entries(record(stored)).filter(
      (entry): entry is [string, number] => typeof entry[1] === "number",
    ),
  );
}
