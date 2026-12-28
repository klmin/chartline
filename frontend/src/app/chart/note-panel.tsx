import { type FormEvent, useState } from "react";

import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { NOTE_MAX, notes, NOTES_MAX, setNote } from "@/lib/notes";

/** 왜 샀는지, 언제 팔지 적어 두는 칸 */
export function NotePanel({ code }: { /** 대문자 */ code: string }) {
  const { value: all, saved } = useStoredValue(notes);
  const text = all?.[code];
  const full = !text && Object.keys(all ?? {}).length >= NOTES_MAX;
  const [message, setMessage] = useState<string>();
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const written = String(new FormData(event.currentTarget).get("note"));
    notes.update((current) => setNote(current, code, written));
    setMessage(written.trim() ? "적었습니다." : "비웠습니다.");
  };
  return (
    <section aria-label="메모" className="card note">
      <h2>메모</h2>
      {full ? (
        <p>메모는 {NOTES_MAX}종목까지입니다. 다른 종목의 메모를 비우고 적으세요.</p>
      ) : (
        <form onSubmit={submit} onChange={() => setMessage(undefined)}>
          <textarea
            key={text} // 저장한 값이 바뀌면(다른 탭 포함) 그 값으로 다시 채운다
            name="note"
            aria-label="이 종목의 메모"
            placeholder="산 이유, 팔 조건, 확인할 일정"
            rows={3}
            maxLength={NOTE_MAX}
            defaultValue={text}
          />
          <button type="submit">저장</button>
        </form>
      )}
      {message && <p role="status">{message}</p>}
      {!saved && <p role="status">브라우저에 저장하지 못했습니다. 이 탭에서만 유지됩니다.</p>}
      <p className="muted">
        지금 쓰는 브라우저나 앱에만 저장하고 서버로 보내지 않습니다. 첫 화면의 내보내기에 함께
        들어갑니다.
      </p>
    </section>
  );
}
