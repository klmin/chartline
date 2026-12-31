import { useEffect, useRef, useState } from "react";

import { copyOwner } from "@/lib/account-copy";
import {
  backupState,
  daysBetween,
  isDue,
  isEmpty,
  later,
  LATER_DAYS,
  started,
} from "@/lib/backup-reminder";
import { exportBackup } from "@/lib/backup-store";
import { isoDate } from "@/lib/chart-data";
import { holdings } from "@/lib/holdings";
import { useAccountStatus } from "@/lib/hooks/use-account-status";
import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { useToday } from "@/lib/hooks/use-today";
import { myPrices } from "@/lib/my-prices";
import { notes } from "@/lib/notes";
import { sales } from "@/lib/sales";
import { watchlist } from "@/lib/watchlist";

/** 내보낸 지 오래됐고 그 뒤 바뀐 것이 있으면 알린다. 브라우저 기록을 지우면 되살릴 수 없다. 계정과 맞추고 있으면 알리지 않는다 */
export function BackupReminder() {
  const { value: state } = useStoredValue(backupState);
  const { value: watched } = useStoredValue(watchlist);
  const { value: prices } = useStoredValue(myPrices);
  const { value: own } = useStoredValue(holdings);
  const { value: memos } = useStoredValue(notes);
  const { value: sold } = useStoredValue(sales);
  const { value: owner } = useStoredValue(copyOwner);
  const { syncing } = useAccountStatus();
  const [done, setDone] = useState<string>();
  const box = useRef<HTMLDivElement>(null);
  const today = useToday();
  const backup =
    (owner === null || syncing === false) && watched && prices && own && memos && sold
      ? { watchlist: watched, prices, holdings: own, notes: memos, sales: sold }
      : undefined;
  const first = backup !== undefined && !state && !isEmpty(backup);
  useEffect(() => {
    if (first && today) backupState.update((now) => now ?? started(today));
  }, [first, today]);

  const due = backup && state && today && isDue(state, backup, today);
  if (!due && !done) return null;
  const finish = (text: string) => {
    setDone(text);
    box.current?.focus({ preventScroll: true }); // 누른 단추가 사라진다
  };
  return (
    <div ref={box} role="status" tabIndex={-1} className="reminder">
      {due ? (
        <>
          <span>
            {state.exported
              ? `마지막으로 내보낸 지 ${daysBetween(state.exported, today)}일 지났고, 그 뒤 바뀐 것이 있습니다.`
              : "아직 파일로 내보낸 적이 없습니다."}{" "}
            인터넷 사용 기록을 지우면 {owner && "계정에 저장하지 못한 채 "}적어 둔 것이 모두
            사라집니다.
          </span>
          <button
            type="button"
            onClick={() => {
              exportBackup();
              finish("파일로 내보냈습니다. 내려받은 파일을 잘 보관하세요.");
            }}
          >
            지금 내보내기
          </button>
          <button
            type="button"
            onClick={() => {
              backupState.update((now) => now && later(now, isoDate(new Date())));
              finish(`${LATER_DAYS}일 뒤에 다시 알립니다.`);
            }}
          >
            나중에
          </button>
        </>
      ) : (
        done
      )}
    </div>
  );
}

/** "마지막으로 내보낸 날은 2026-12-29 입니다." */
export function LastExport() {
  const { value: state } = useStoredValue(backupState);
  return state?.exported ? <> 마지막으로 내보낸 날은 {state.exported} 입니다.</> : null;
}
