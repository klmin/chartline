import { useEffect } from "react";

import type { Chart } from "@/lib/api/chart";
import { useStorageNote } from "@/lib/hooks/use-storage-note";
import { useWatchlist } from "@/lib/hooks/use-watchlist";
import { addTo, fillName, removeFrom, WATCHLIST_MAX, watchlist } from "@/lib/watchlist";

/** 관심종목에 넣고 빼는 버튼. 추가는 이 종목의 차트를 받은 뒤에만 할 수 있다(없는 종목이 들어가지 않게) */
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
  return (
    <p>
      {watched ? (
        <button type="button" onClick={() => watchlist.update((list) => removeFrom(list, key))}>
          관심종목 빼기
        </button>
      ) : (
        <button
          type="button"
          disabled={!name || full}
          onClick={() => name && watchlist.update((list) => addTo(list, { code: key, name }))}
        >
          관심종목 추가
        </button>
      )}
      {!watched && full && ` 관심종목은 ${WATCHLIST_MAX}개까지입니다. 다른 종목을 빼고 추가하세요.`}
      {!saved && <span role="status"> {note.unsaved}</span>}
    </p>
  );
}
