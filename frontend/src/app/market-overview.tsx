"use client";

import { useQuery } from "@tanstack/react-query";

import { overviewQueries } from "@/lib/api/overview";
import { useIndexExtended } from "@/lib/hooks/use-index-extended";
import { useTrends } from "@/lib/hooks/use-trends";

import { InfoTitle } from "./info";
import { QuoteCard } from "./quote-card";

export function MarketOverview() {
  const { data, error, errorUpdateCount } = useQuery(overviewQueries.market());
  const items = data?.groups.flatMap((group) => group.items) ?? [];
  const trends = useTrends(items.filter((item) => item.has_chart).map((item) => item.code));
  const extended = useIndexExtended();
  // 데이터 없이 다시 시도하는 동안에는 error 가 비워진다 — 안내가 깜빡이지 않게 실패한 적이 있으면 유지한다
  const failed = error !== null || (!data && errorUpdateCount > 0);
  return (
    <section aria-label="글로벌 시황" className="card overview">
      <InfoTitle title="글로벌 시황">
        <p>
          야후의 비공식 시세라 늦거나 틀릴 수 있습니다. 선물은 더 늦게 올 수 있습니다. 등락은 전
          거래일 종가 대비이고, 시각은 그 값이 나온 때입니다. 작은 선은 최근 한 달의 종가입니다.
        </p>
        <p>
          지수에는 시간외 거래가 없습니다. 프리마켓과 애프터마켓에는 그 지수를 따라가는 ETF 의
          등락을 함께 보입니다.
        </p>
        <p>미 국채 2년·20년과 장단기 금리차는 미 재무부가 하루 한 번 내는 값입니다.</p>
      </InfoTitle>
      {failed && (
        <p role="alert">
          시황을 {data ? "새로 " : ""}받지 못했습니다. 1분마다 다시 시도합니다.
          {data && " 아래는 마지막으로 받은 값입니다."}
        </p>
      )}
      {!data && !failed && <p>불러오는 중…</p>}
      {data?.groups.map((group) => (
        <div key={group.name}>
          {group.note ? (
            <InfoTitle title={group.name} level="h3">
              {group.note}
            </InfoTitle>
          ) : (
            <h3>{group.name}</h3>
          )}
          <ul aria-label={group.name}>
            {group.items.map((item) => (
              <li key={item.code}>
                <QuoteCard
                  {...item}
                  trend={trends?.get(item.code)}
                  extended={extended.get(item.code)}
                />
              </li>
            ))}
          </ul>
          {group.note && <p className="muted">참고값이며 매매 신호가 아닙니다.</p>}
        </div>
      ))}
    </section>
  );
}
