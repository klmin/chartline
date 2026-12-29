import type { Backup } from "@/lib/backup";
import { isDay } from "@/lib/sales";
import { createStoredValue } from "@/lib/stored-value";

/** 언제 내보냈고 언제부터 다시 알릴지. 날은 모두 yyyy-mm-dd(현지) */
export type BackupState = {
  /** 마지막으로 내보낸 날. 내보낸 적이 없으면 null */
  exported: string | null;
  /** 그때 내용의 지문. 지금과 다르면 그 뒤에 바뀐 것이다 */
  digest: string;
  /** 이날부터 알린다 */
  remindFrom: string;
};

export const REMIND_DAYS = 30; // 내보낸 뒤
export const LATER_DAYS = 7; // 처음 적었거나 "나중에"를 누른 뒤

/** 화면 설정처럼 이 브라우저의 일이라 내보내는 파일에는 넣지 않는다 */
export const backupState = createStoredValue("chartline.backup", parseBackupState);

export function parseBackupState(stored: unknown): BackupState | null {
  const { exported, digest, remindFrom } = Object(stored);
  if (!(exported === null || isDay(exported)) || typeof digest !== "string" || !isDay(remindFrom))
    return null;
  return { exported, digest, remindFrom };
}

/** 날짜만 적으면 UTC 자정이라 서머타임과 상관없이 하루가 24시간이다 */
const DAY_MS = 86_400_000;
export const addDays = (day: string, days: number) =>
  new Date(Date.parse(day) + days * DAY_MS).toISOString().slice(0, 10);
export const daysBetween = (from: string, to: string) =>
  Math.round((Date.parse(to) - Date.parse(from)) / DAY_MS);

/** 순서만 다르면 같은 글이 된다. 지웠다가 되돌린 것은 맨 뒤로 간다 */
const unordered = (items: readonly unknown[]) =>
  items.map((item) => JSON.stringify(item)).toSorted();

/** 내용의 지문(FNV-1a 32비트). 같은지만 견준다. 저절로 바뀌는 것(이름 채우기, 알림 표시)과 순서는 뺀다 */
export function digestOf({ watchlist, prices, holdings, notes, sales }: Backup): string {
  const text = JSON.stringify([
    unordered(watchlist.map(({ code }) => code)),
    unordered(
      Object.entries(prices).map(([code, own]) => [code, own.map((p) => [p.price, p.memo])]),
    ),
    unordered(holdings.map(({ code, quantity, price }) => [code, quantity, price])),
    unordered(Object.entries(notes)),
    unordered(sales),
  ]);
  let hash = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) hash = Math.imul(hash ^ text.charCodeAt(i), 0x01000193);
  return (hash >>> 0).toString(16);
}

export const isEmpty = (backup: Backup) =>
  Object.values(backup).every((part) => Object.keys(part).length === 0);

/** 적은 것을 처음 보았을 때. 적자마자 알리지 않는다 */
export const started = (today: string): BackupState => ({
  exported: null,
  digest: "",
  remindFrom: addDays(today, LATER_DAYS),
});

export const exportedOn = (today: string, backup: Backup): BackupState => ({
  exported: today,
  digest: digestOf(backup),
  remindFrom: addDays(today, REMIND_DAYS),
});

export const later = (state: BackupState, today: string): BackupState => ({
  ...state,
  remindFrom: addDays(today, LATER_DAYS),
});

/** 알릴 때가 됐고, 내보낸 뒤에 바뀐 것이 있는지 */
export const isDue = (state: BackupState, backup: Backup, today: string): boolean =>
  today >= state.remindFrom && !isEmpty(backup) && digestOf(backup) !== state.digest;
