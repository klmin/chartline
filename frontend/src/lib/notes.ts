import { createStoredValue } from "@/lib/stored-value";
import { SYMBOL_CODE } from "@/lib/watchlist";

/** 종목 코드(대문자) → 직접 적은 메모 */
export type Notes = Readonly<Record<string, string>>;

export const NOTE_MAX = 500; // 글자
export const NOTES_MAX = 200; // 종목

/** 관심종목처럼 브라우저에 둔다. 로그인하면 계정에도 저장한다(ADR 0038) */
export const notes = createStoredValue("chartline.notes", (stored) => parseNotes(stored));

export const cleanNote = (text: string) => text.trim().slice(0, NOTE_MAX);

/** 형식이 틀리거나 빈 것을 버리고 앞의 max 개만 */
export function parseNotes(stored: unknown, max = NOTES_MAX): Notes {
  const items = Object.entries(Object(stored)).flatMap(([code, raw]) => {
    const text = typeof raw === "string" ? cleanNote(raw) : "";
    return SYMBOL_CODE.test(code) && text ? [[code, text] as const] : [];
  });
  return Object.fromEntries(items.slice(0, max));
}

/** 카드에 보일 첫 줄. 저장할 때 앞의 빈 줄을 떼어 늘 글이 있다 */
export const firstLine = (note: string) => note.split(/\r?\n/, 1)[0]!.trimEnd();

/** 비우면 지운다 */
export function setNote(all: Notes, code: string, text: string): Notes {
  return Object.hasOwn(all, code)
    ? parseNotes({ ...all, [code]: text })
    : mergeNotes(all, { [code]: text });
}

/** all 은 그대로 두고 added 에만 있는 종목을 남은 자리만큼 더한다. 숫자뿐인 코드는 객체에서 늘 앞에 오므로 합친 뒤에 자르면 지금 것이 밀려난다 */
export function mergeNotes(all: Notes, added: Notes): Notes {
  const rest = Object.entries(added)
    .filter(([code]) => !Object.hasOwn(all, code))
    .slice(0, NOTES_MAX - Object.keys(all).length);
  return parseNotes({ ...all, ...Object.fromEntries(rest) });
}
