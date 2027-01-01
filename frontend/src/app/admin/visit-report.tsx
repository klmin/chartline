"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { notFound } from "next/navigation";
import { useState } from "react";

import { errorMessage, isNotFound } from "@/lib/api/error-message";
import { type VisitStats, visitQueries } from "@/lib/api/visits";

import styles from "./admin.module.css";
import { DailyVisitors } from "./daily-visitors";
import { countryName, pageName, sourceName } from "./names";
import { VisitLogs } from "./visit-logs";

const PERIODS = [
  { days: 1, label: "오늘" },
  { days: 7, label: "7일" },
  { days: 30, label: "30일" },
] as const;

/** 관리자가 아니면 없는 주소와 같은 화면을 보인다. 알기 전에는 아무것도 보이지 않는다 */
export function VisitReport() {
  const [days, setDays] = useState<number>(7);
  const { data, error } = useQuery(visitQueries.stats(days));
  if (isNotFound(error)) notFound();
  if (error) {
    return (
      <main>
        <p role="alert">{errorMessage(error, "방문 통계를 불러오지 못했습니다")}</p>
      </main>
    );
  }
  if (!data) return <main />;
  const full = data.days.filter(({ views }) => views >= data.daily_limit);
  return (
    <main className={styles.page}>
      <header>
        <h1>방문 통계</h1>
        <Link href="/admin/community">신고 처리</Link>
        <div role="group" aria-label="기간" className="segments">
          {PERIODS.map((period) => (
            <button
              key={period.days}
              type="button"
              aria-pressed={period.days === days}
              onClick={() => setDays(period.days)}
            >
              {period.label}
            </button>
          ))}
        </div>
      </header>
      {full.length > 0 && (
        <p role="alert">
          {full.map(({ day }) => day).join(", ")} 은 하루 상한({data.daily_limit.toLocaleString()}
          번)에 닿아 그 뒤의 방문을 세지 않았습니다.
        </p>
      )}
      <section aria-label="합계" className={`card ${styles.totals}`}>
        <dl>
          <div>
            <dt>방문자</dt>
            <dd>{data.visitors.toLocaleString()}</dd>
          </div>
          <div>
            <dt>화면 수</dt>
            <dd>{data.views.toLocaleString()}</dd>
          </div>
        </dl>
        {data.days.length > 1 && <DailyVisitors days={data.days} />}
        <p className="muted">
          방문자는 하루 단위로 셉니다. 같은 사람이 이틀 오면 두 명입니다. 봇과 관리자는 뺍니다.
          종목은 5분쯤 늦게 더합니다.
        </p>
      </section>
      <div className={styles.rankings}>
        <Ranking title="유입 경로" unit="번" items={data.top.source} name={sourceName} />
        <Ranking title="많이 본 화면" unit="번" items={data.top.path} name={pageName} />
        <Ranking title="많이 본 종목" unit="번" items={data.top.symbol} name={symbolLink} />
        <Ranking title="나라" unit="명" items={data.top.country} name={countryName} />
        <Ranking title="기기" unit="명" items={data.top.device} />
        <Ranking title="브라우저" unit="명" items={data.top.browser} />
      </div>
      <VisitLogs />
    </main>
  );
}

const symbolLink = (code: string) => (
  <Link href={`/chart?code=${encodeURIComponent(code)}`}>{code}</Link>
);

type RankingProps = {
  title: string;
  unit: string;
  items: VisitStats["top"][string] | undefined;
  name?: (key: string) => React.ReactNode;
};

function Ranking({ title, unit, items = [], name = (key) => key }: RankingProps) {
  const most = items[0]?.count ?? 0;
  return (
    <section aria-label={title} className="card">
      <h2>{title}</h2>
      {items.length === 0 ? (
        <p className="muted">아직 없습니다.</p>
      ) : (
        <ol className={styles.ranking}>
          {items.map(({ key, count }) => (
            <li key={key}>
              <span>{name(key)}</span>
              <strong>
                {count.toLocaleString()}
                {unit}
              </strong>
              <i style={{ width: `${(count / most) * 100}%` }} />
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
