import { holdings } from "@/lib/holdings";
import { myPrices } from "@/lib/my-prices";
import { notes } from "@/lib/notes";
import { holdingsShape, notesShape, pricesShape, salesShape, watchlistShape } from "@/lib/rebase";
import { sales } from "@/lib/sales";
import { createStoredValue } from "@/lib/stored-value";
import { createSyncedValue } from "@/lib/synced-value";
import { watchlist } from "@/lib/watchlist";

/** 브라우저의 사본이 누구 것인지(user.id). null 이면 로그인하지 않고 적은 것이다 */
export const copyOwner = createStoredValue("chartline.account", (stored) =>
  typeof stored === "string" && stored ? stored : null,
);

/** 다른 사람이 로그인해 사본을 비울 때, 아직 보내지 못한 것을 주인별로 따로 둔다 */
export const unsentOf = (id: string) =>
  createStoredValue<Readonly<Record<string, unknown>>>(`chartline.unsent.${id}`, (stored) =>
    Object(stored),
  );

/** 계정과 맞추는 다섯 가지. kind 는 API 의 이름이다 */
export const createSyncedValues = () => [
  createSyncedValue({
    kind: "watchlist",
    label: "관심종목",
    store: watchlist,
    shape: watchlistShape,
  }),
  createSyncedValue({ kind: "my_prices", label: "내 가격", store: myPrices, shape: pricesShape }),
  createSyncedValue({
    kind: "holdings",
    label: "보유 종목",
    store: holdings,
    shape: holdingsShape,
  }),
  createSyncedValue({ kind: "notes", label: "메모", store: notes, shape: notesShape }),
  createSyncedValue({ kind: "sales", label: "판 기록", store: sales, shape: salesShape }),
];
