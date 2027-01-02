import { useEffect } from "react";

import type { Chart } from "@/lib/api/chart";
import { useStorageNote } from "@/lib/hooks/use-storage-note";
import { useWatchlist } from "@/lib/hooks/use-watchlist";
import { addTo, fillName, removeFrom, WATCHLIST_MAX, watchlist } from "@/lib/watchlist";

/** 관심종목에 넣고 빼는 하트. 추가는 이 종목의 차트를 받은 뒤에만 할 수 있다(없는 종목이 들어가지 않게) */
export function WatchButton({ code, symbol }: { code: string; symbol?: Chart["symbol"] }) {
  const { items, saved } = useWatchlist();
  const note = useStorageNote();
  const key = code.toUpperCase();
  // 종목을 옮기는 동안에는 이전 종목의 응답이 잠시 남아 있다
  const name = symbol?.code === key ? symbol.name : undefined;
  const watched = items?.find((item) => item.code === key);

  const unnamed = watched?.name === key;
  useEffect(() => {
    if (unnamed && name && name !== key)
      watchlist.update((list) => fillName(list, { code: key, name }));
  }, [unnamed, name, key]);

  if (!items) return null;
  const full = items.length >= WATCHLIST_MAX;
  const label = watched ? "관심종목 빼기" : "관심종목 추가";
  const toggle = () => {
    if (watched) watchlist.update((list) => removeFrom(list, key));
    else if (name) watchlist.update((list) => addTo(list, { code: key, name }));
  };
  return (
    <>
      <button
        type="button"
        className={watched ? "heart on" : "heart"}
        aria-label={label}
        title={label}
        disabled={!watched && (!name || full)}
        onClick={toggle}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 20.5 4.2 12.9a5 5 0 0 1 7.1-7.1l.7.7.7-.7a5 5 0 0 1 7.1 7.1Z" />
        </svg>
      </button>
      {!watched && full && (
        <p>관심종목은 {WATCHLIST_MAX}개까지입니다. 다른 종목을 빼고 추가하세요.</p>
      )}
      {!saved && <p role="status">{note.unsaved}</p>}
    </>
  );
}
