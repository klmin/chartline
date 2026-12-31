import { useState } from "react";

import { useStorageNote } from "@/lib/hooks/use-storage-note";
import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { cleanNote, NOTE_MAX, notes, NOTES_MAX, setNote } from "@/lib/notes";

import { InfoTitle } from "../info";

/** 왜 샀는지, 언제 팔지 적어 두는 칸. 적는 대로 저장해 화면을 옮겨도 남는다 */
export function NotePanel({
  code,
  known,
}: {
  /** 대문자 */
  code: string;
  /** 시세가 있는 종목인지. 아니어도(상장폐지, 장애) 적어 둔 메모는 읽고 지울 수 있다 */
  known: boolean;
}) {
  const { value: all, saved } = useStoredValue(notes);
  const note = useStorageNote();
  const text = all?.[code] ?? "";
  const [draft, setDraft] = useState<string>();
  if (!known && !text && draft === undefined) return null;
  // 저장할 때 앞뒤 빈칸을 떼므로 적는 동안에는 친 그대로 보인다. 다른 탭에서 바뀌면 그 값을 보인다
  const shown = draft !== undefined && cleanNote(draft) === text ? draft : text;
  const full = !text && Object.keys(all ?? {}).length >= NOTES_MAX;
  return (
    <section aria-label="메모" className="card note">
      <InfoTitle title="메모">
        적는 대로 저장합니다. {note.kept} 첫 화면의 내보내기에 함께 들어갑니다.
      </InfoTitle>
      {full ? (
        <p>메모는 {NOTES_MAX}종목까지입니다. 다른 종목의 메모를 비우고 적으세요.</p>
      ) : (
        <>
          <textarea
            aria-label="이 종목의 메모"
            aria-describedby="note-length"
            placeholder="산 이유, 팔 조건, 확인할 일정"
            rows={3}
            maxLength={NOTE_MAX}
            value={shown}
            onChange={({ currentTarget: { value } }) => {
              setDraft(value);
              notes.update((current) => setNote(current, code, value));
            }}
          />
          <p id="note-length" className="muted">
            {shown.length}/{NOTE_MAX}자
          </p>
        </>
      )}
      {!saved && <p role="status">{note.unsaved}</p>}
    </section>
  );
}
