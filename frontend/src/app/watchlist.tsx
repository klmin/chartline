"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { quoteQueries } from "@/lib/api/quotes";
import { backupState } from "@/lib/backup-reminder";
import { holdings } from "@/lib/holdings";
import { useStorageNote } from "@/lib/hooks/use-storage-note";
import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { useTrends } from "@/lib/hooks/use-trends";
import { useWatchlist } from "@/lib/hooks/use-watchlist";
import { myPrices, cardNote, NO_PRICES } from "@/lib/my-prices";
import { firstLine, notes } from "@/lib/notes";
import { sortByChange, WATCH_ORDERS, type WatchOrder, watchOrder } from "@/lib/watch-order";
import { groupOf, groupsIn, type WatchGroup, watchGroup } from "@/lib/watch-group";
import { watchView } from "@/lib/watch-view";
import { sales } from "@/lib/sales";
import { moveIn, removeFrom, type Watchlist as Items, watchlist } from "@/lib/watchlist";

import { BackupReminder, LastExport } from "./backup-reminder";
import { BackupTools } from "./backup-tools";
import { InfoTitle } from "./info";
import { QuoteCard } from "./quote-card";
import { WatchTable } from "./watch-table";

export function Watchlist() {
  const { items, saved } = useWatchlist();
  // 가져오기는 내 가격선, 보유 종목, 메모, 판 기록도 저장한다
  const { saved: pricesSaved } = useStoredValue(myPrices);
  const { saved: holdingsSaved } = useStoredValue(holdings);
  const { saved: notesSaved } = useStoredValue(notes);
  const { saved: salesSaved } = useStoredValue(sales);
  const { saved: backupSaved } = useStoredValue(backupState);
  const { value: order, saved: orderSaved } = useStoredValue(watchOrder);
  const { value: picked, saved: groupSaved } = useStoredValue(watchGroup);
  const { value: view, saved: viewSaved } = useStoredValue(watchView);
  const [sorting, setSorting] = useState(false);
  const note = useStorageNote();
  const groups = groupsIn(items ?? []);
  const group = groups.find(({ key }) => key === picked)?.key ?? "all"; // 고른 묶음이 비면 모두 보인다
  const several = (items?.length ?? 0) > 1;
  // 등락순이거나 일부만 보는 동안은 옮길 자리가 보이지 않는다
  const table = view === "table";
  const sortable = several && !table && order === "mine" && group === "all";
  return (
    <section aria-label="관심종목" className="card overview">
      <header>
        <InfoTitle title="관심종목">
          <p>
            {note.account
              ? "보이는 순서와 묶음은 이 브라우저에만 남습니다."
              : "다른 PC 나 브라우저에는 보이지 않습니다."}{" "}
            내보내기는 관심종목, 내 가격선, 보유 종목, 메모, 판 기록을 파일로 저장하고, 가져오기는
            지금 목록을 둔 채 파일의 것을 더합니다.
          </p>
          <p>
            시세는 1분마다 받는 야후의 비공식 값이라 늦거나 틀릴 수 있습니다. 시각은 그 값이 나온
            때입니다. 프리마켓과 애프터마켓의 등락은 바로 앞 정규장 종가 대비입니다.
          </p>
        </InfoTitle>
        <div className="tools">
          {several && !table && order && (
            <select
              aria-label="보이는 순서"
              value={order}
              onChange={(e) => watchOrder.update(() => e.target.value as WatchOrder)}
            >
              {WATCH_ORDERS.map(({ key, label }) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          )}
          {sortable && (
            <button
              type="button"
              className="toggle"
              aria-pressed={sorting}
              onClick={() => setSorting((on) => !on)}
            >
              순서 바꾸기
            </button>
          )}
          {view && items && items.length > 0 && (
            <button
              type="button"
              className="toggle"
              aria-pressed={table}
              onClick={() => watchView.update(() => (table ? "cards" : "table"))}
            >
              상태 표
            </button>
          )}
          <BackupTools />
        </div>
      </header>
      <BackupReminder />
      {groups.length > 0 && (
        <div role="group" aria-label="묶음" className="segments">
          {groups.map(({ key, label }) => (
            <button
              key={key}
              type="button"
              aria-pressed={key === group}
              onClick={() => watchGroup.update(() => key)}
            >
              {label}
            </button>
          ))}
        </div>
      )}
      {items?.length === 0 && (
        <p>종목을 검색해 차트를 열고 &quot;관심종목 추가&quot;를 누르면 여기에 모입니다.</p>
      )}
      {items &&
        items.length > 0 &&
        (table ? (
          <WatchTable
            items={items.filter(({ code }) => group === "all" || groupOf(code) === group)}
          />
        ) : (
          <Cards
            items={items}
            group={group}
            order={order ?? "mine"}
            sorting={sorting && sortable}
          />
        ))}
      {!(
        saved &&
        orderSaved &&
        groupSaved &&
        viewSaved &&
        pricesSaved &&
        holdingsSaved &&
        notesSaved &&
        salesSaved &&
        backupSaved
      ) && <p role="status">{note.unsaved}</p>}
      <p>
        <small>
          {note.account
            ? note.kept
            : "이 브라우저나 앱에만 저장되고, 인터넷 사용 기록을 지우면 사라질 수 있습니다."}
          <LastExport />
        </small>
      </p>
    </section>
  );
}

const ORDER = [
  { step: -1, label: "앞으로", mark: "←" },
  { step: 1, label: "뒤로", mark: "→" },
] as const;

function Cards({
  items,
  group,
  order,
  sorting,
}: {
  items: Items;
  group: WatchGroup;
  order: WatchOrder;
  /** 켜면 옮기는 단추가 나온다. 모두를 내 순서로 볼 때만 켠다 */
  sorting: boolean;
}) {
  const codes = items.map((item) => item.code).toSorted(); // 순서나 묶음만 바꿨을 때 다시 받지 않는다
  const visible = group === "all" ? items : items.filter(({ code }) => groupOf(code) === group);
  const { data, error, errorUpdateCount } = useQuery(quoteQueries.symbols(codes));
  const { value: prices } = useStoredValue(myPrices);
  const { value: memos } = useStoredValue(notes);
  const note = (code: string) => {
    const price = quotes.get(code)?.quote?.price;
    if (price === undefined) return undefined;
    return cardNote(prices?.[code] ?? NO_PRICES, price, code);
  };
  const trends = useTrends(codes);
  // 종목을 넣고 빼면 새 요청이라 data 가 빈다. 받을 때까지, 실패해도 나머지 시세를 그대로 둔다
  const [last, setLast] = useState(data);
  if (data && data !== last) setLast(data);
  const shown = data ?? last;
  // 데이터 없이 다시 시도하는 동안에도 안내를 유지한다(market-overview.tsx 와 같다)
  const failed = error !== null || (!data && errorUpdateCount > 0);
  const quotes = new Map(shown?.items.map((item) => [item.code, item]));
  return (
    <>
      {failed && (
        <p role="alert">
          시세를 {shown ? "새로 " : ""}받지 못했습니다. 1분마다 다시 시도합니다.
          {shown && " 아래는 마지막으로 받은 값입니다."}
        </p>
      )}
      <ul aria-label="관심종목">
        {sortByChange(visible, order, quotes).map(({ code, name }, i) => (
          <li key={code}>
            <QuoteCard
              code={code}
              name={name}
              unit={quotes.get(code)?.unit ?? "price"}
              quote={quotes.get(code)?.quote ?? null}
              trend={trends?.get(code)}
              note={note(code)}
              memo={memos?.[code] && firstLine(memos[code])}
            />
            <button
              type="button"
              aria-label={`${name} 빼기`}
              onClick={() => watchlist.update((list) => removeFrom(list, code))}
            >
              ×
            </button>
            {sorting && (
              <div className="order">
                {ORDER.map(({ step, label, mark }) => (
                  <button
                    key={step}
                    type="button"
                    aria-label={`${name} ${label}`}
                    // disabled 로 막으면 끝에 닿을 때 자판의 초점을 잃는다
                    aria-disabled={!items[i + step]}
                    onClick={() => watchlist.update((list) => moveIn(list, code, step))}
                  >
                    {mark}
                  </button>
                ))}
              </div>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}
