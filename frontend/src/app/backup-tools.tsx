import { type ChangeEvent, useRef, useState } from "react";

import { type Backup, merge, mergeText, parseBackup } from "@/lib/backup";
import { currentBackup, exportBackup } from "@/lib/backup-store";
import { holdings } from "@/lib/holdings";
import { myPrices } from "@/lib/my-prices";
import { notes } from "@/lib/notes";
import { sales } from "@/lib/sales";
import { watchlist } from "@/lib/watchlist";

const MAX_BYTES = 1_000_000; // 가득 채워도 수백 KB 다. 엉뚱한 큰 파일을 읽느라 멈추지 않게 한다

const EMPTY: Backup = { watchlist: [], prices: {}, holdings: [], notes: {}, sales: [] };

/** 관심종목, 내 가격선, 보유 종목, 메모, 판 기록을 파일로 내보내고 가져온다. 다른 브라우저나 PC 앱으로 옮길 때도 쓴다 */
export function BackupTools() {
  const picker = useRef<HTMLInputElement>(null);
  const [message, setMessage] = useState<string>();

  const load = async ({ currentTarget: input }: ChangeEvent<HTMLInputElement>) => {
    const [file] = input.files ?? [];
    if (!file) return;
    const added = file.size <= MAX_BYTES ? parseBackup(await file.text().catch(() => "")) : null;
    input.value = ""; // 같은 파일을 다시 골라도 알림이 온다
    if (!added) {
      setMessage("chartline 에서 내보낸 파일이 아닙니다.");
      return;
    }
    setMessage(mergeText(currentBackup(), added));
    watchlist.update((list) => merge({ ...EMPTY, watchlist: list }, added).watchlist);
    myPrices.update((prices) => merge({ ...EMPTY, prices }, added).prices);
    holdings.update((list) => merge({ ...EMPTY, holdings: list }, added).holdings);
    notes.update((all) => merge({ ...EMPTY, notes: all }, added).notes);
    sales.update((all) => merge({ ...EMPTY, sales: all }, added).sales);
  };

  return (
    <>
      <button type="button" onClick={exportBackup}>
        내보내기
      </button>
      <button type="button" onClick={() => picker.current?.click()}>
        가져오기
      </button>
      <input
        ref={picker}
        type="file"
        accept=".json,application/json"
        aria-label="백업 파일"
        hidden
        onChange={load}
      />
      {message && <span role="status">{message}</span>}
    </>
  );
}
