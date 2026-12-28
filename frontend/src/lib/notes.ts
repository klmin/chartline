import { createStoredValue } from "@/lib/stored-value";
import { SYMBOL_CODE } from "@/lib/watchlist";

/** 종목 코드(대문자) → 직접 적은 메모 */
export type Notes = Readonly<Record<string, string>>;

export const NOTE_MAX = 500; // 글자
export const NOTES_MAX = 200; // 종목

/** 관심종목처럼 브라우저에 두고 서버로 보내지 않는다(ADR 0018) */
export const notes = createStoredValue("chartline.notes", parseNotes);

/** 형식이 틀리거나 빈 것을 버리고 앞의 NOTES_MAX 개만 */
export function parseNotes(stored: unknown): Notes {
  const items = Object.entries(Object(stored)).flatMap(([code, raw]) => {
    const text = typeof raw === "string" ? raw.trim().slice(0, NOTE_MAX) : "";
    return SYMBOL_CODE.test(code) && text ? [[code, text] as const] : [];
  });
  return Object.fromEntries(items.slice(0, NOTES_MAX));
}

/** 비우면 지운다 */
export function setNote(all: Notes, code: string, text: string): Notes {
  return parseNotes({ ...all, [code]: text });
}

/** all 은 그대로 두고 added 에만 있는 종목을 더한다 */
export function mergeNotes(all: Notes, added: Notes): Notes {
  const rest = Object.entries(added).filter(([code]) => !Object.hasOwn(all, code));
  return parseNotes({ ...all, ...Object.fromEntries(rest) });
}
