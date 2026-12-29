import { type Backup, backupText } from "@/lib/backup";
import { backupState, exportedOn } from "@/lib/backup-reminder";
import { isoDate } from "@/lib/chart-data";
import { saveFile } from "@/lib/download";
import { holdings } from "@/lib/holdings";
import { myPrices } from "@/lib/my-prices";
import { notes } from "@/lib/notes";
import { sales } from "@/lib/sales";
import { watchlist } from "@/lib/watchlist";

/** 지금 브라우저에 있는 것 */
export const currentBackup = (): Backup => ({
  watchlist: watchlist.current().value,
  prices: myPrices.current().value,
  holdings: holdings.current().value,
  notes: notes.current().value,
  sales: sales.current().value,
});

/** 파일로 저장하고 내보낸 날을 적는다. 저장 창에서 취소했는지는 브라우저가 알려 주지 않는다 */
export function exportBackup() {
  const backup = currentBackup();
  const today = isoDate(new Date());
  const file = new Blob([backupText(backup)], { type: "application/json" });
  saveFile(file, `chartline-${today}.json`);
  backupState.update(() => exportedOn(today, backup));
}
