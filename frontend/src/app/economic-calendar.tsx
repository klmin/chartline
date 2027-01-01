"use client";

import { useQuery } from "@tanstack/react-query";

import {
  type EconomicCalendar as Calendar,
  economyQueries,
  type Indicator,
  type RateDecision,
  type Reading,
} from "@/lib/api/economy";
import { daysLeftText, koreaDaysLeft } from "@/lib/earnings";
import { periodText, rangeText, valueText } from "@/lib/economy";
import { changeText, koreaTimeText } from "@/lib/fed-rates";
import { useKoreaToday } from "@/lib/hooks/use-today";

import { InfoTitle } from "./info";
import { MonthCalendar } from "./month-calendar";
import { NewYorkFedNotice } from "./new-york-fed-notice";
import { PerAccount } from "./per-account";

const SHOWN = 8; // 먼저 보이는 일정의 수

/** 월 달력(ADR 0057)과 미국 지표의 발표 일정, 최근 값(ADR 0043). 제공처마다 따로 받아, 못 받은 칸만 비운다 */
export function EconomicCalendar() {
  const { data, error, errorUpdateCount } = useQuery(economyQueries.calendar());
  const failed = error !== null || (!data && errorUpdateCount > 0);
  if (!data)
    return (
      <section aria-label="경제 일정" className="card">
        {failed ? (
          <p role="alert">경제 일정을 받지 못했습니다. 10분마다 다시 시도합니다.</p>
        ) : (
          <p>불러오는 중…</p>
        )}
      </section>
    );
  return (
    <>
      {/* 배포하는 동안 옛 서버가 답하면 달력의 자료가 없다 */}
      {data.holidays && (
        <PerAccount>
          <MonthCalendar {...data} />
        </PerAccount>
      )}
      <Events {...data} failed={failed} />
      <Results {...data} />
    </>
  );
}

function Events({
  events,
  bea_dates_missing,
  bls_dates_checked_on,
  failed,
}: Pick<Calendar, "events" | "bea_dates_missing" | "bls_dates_checked_on"> & { failed: boolean }) {
  const later = events.slice(SHOWN);
  return (
    <section aria-label="다가오는 일정" className="card events">
      <InfoTitle title="다가오는 일정">
        미국 지표와 금리 결정이 나오는 때입니다. CPI, PPI, 고용 날짜는 {bls_dates_checked_on}에
        확인했고 바뀔 수 있습니다. 시장 예상치는 무료로 공개해도 되는 출처를 찾지 못해 넣지
        않았습니다. 아래 &quot;외부에서 보기&quot;의 경제 캘린더에서 볼 수 있습니다.
      </InfoTitle>
      <p className="muted">한국 시간입니다.</p>
      {failed && <p role="alert">새로 받지 못해 전에 받은 내용을 보입니다.</p>}
      <EventList events={events.slice(0, SHOWN)} />
      {later.length > 0 && (
        <details>
          <summary>이후 일정 {later.length}개</summary>
          <EventList events={later} />
        </details>
      )}
      {bea_dates_missing && <p role="status">GDP와 PCE 발표일을 받지 못했습니다.</p>}
      <p className="muted">
        출처: 미국 예산관리국 OMB(CPI, PPI, 고용), 경제분석국 BEA(GDP, PCE), 연준(FOMC)
      </p>
    </section>
  );
}

function EventList({ events }: Pick<Calendar, "events">) {
  const today = useKoreaToday(); // 화면을 켜 둔 채 자정을 넘겨도 맞는다
  return (
    <ul>
      {events.map(({ name, at }) => (
        <li key={name + at}>
          {name}{" "}
          <span>
            {today && <small>{daysLeftText(koreaDaysLeft(at, today))}</small>}{" "}
            <time dateTime={at}>{koreaTimeText(at)}</time>
          </span>
        </li>
      ))}
    </ul>
  );
}

function Results({ indicators, decision }: Pick<Calendar, "indicators" | "decision">) {
  const unknown = indicators.some(
    ({ latest, previous }) => latest?.value === null || previous?.value === null,
  );
  return (
    <section aria-label="최근 결과" className="card us-market results">
      <h2>최근 결과</h2>
      <Decision decision={decision} />
      {indicators.length > 0 && (
        <table>
          <thead>
            <tr>
              <th scope="col">지표</th>
              <th scope="col">최근</th>
              <th scope="col">그 전</th>
            </tr>
          </thead>
          <tbody>
            {indicators.map((indicator) => (
              <Row key={indicator.name + indicator.basis} {...indicator} />
            ))}
          </tbody>
        </table>
      )}
      {unknown && (
        <p className="muted">
          &quot;–&quot;는 견줄 달의 값이 없어 계산하지 않은 것입니다. 미국 정부가 멈춰(셧다운)
          조사하지 못한 달이 있습니다.
        </p>
      )}
      {indicators.length > 0 && (
        <p className="muted">
          값은 뒤에 고쳐질 수 있어, 처음 발표한 값과 다를 수 있습니다. 매매 신호가 아닙니다.
        </p>
      )}
      <Sources indicators={indicators} />
    </section>
  );
}

function Decision({ decision }: { decision: RateDecision | null }) {
  return (
    <div className="decision">
      <h3>연준의 마지막 금리 결정</h3>
      {decision ? (
        <p>
          <strong>{changeText(decision.change_bp)}</strong>{" "}
          <span className="nowrap">
            {decision.change_bp !== 0 &&
              `${rangeText(decision.previous_low, decision.previous_high)} → `}
            <b>{rangeText(decision.low, decision.high)}</b>
          </span>
          <small>{decision.decided_on} 회의(미국 날짜)</small>
          <small>새 결정은 하루이틀 늦게 보입니다.</small>
        </p>
      ) : (
        <p>마지막 결정을 받지 못했습니다.</p>
      )}
    </div>
  );
}

function Row({ name, basis, meaning, unit, period, latest, previous, failed }: Indicator) {
  const cell = (reading: Reading | null) => (
    <td>
      <strong>{valueText(reading?.value, unit)}</strong>
      {reading && <small>{periodText(reading.period, period)}</small>}
    </td>
  );
  return (
    <tr>
      <th scope="row">
        <b>{name}</b> <span>{basis}</span>
        <small>{meaning}</small>
        {failed && (
          <small>{latest ? "새로 받지 못해 전에 받은 값입니다" : "받지 못했습니다"}</small>
        )}
      </th>
      {cell(latest)}
      {cell(previous)}
    </tr>
  );
}

/** 기관이 정한 문구는 옮기거나 줄이지 않는다. BLS 는 받은 날짜도 적게 한다 */
function Sources({ indicators }: Pick<Calendar, "indicators">) {
  const bls = indicators.find(({ agency }) => agency === "bls");
  const bea = indicators.some(({ agency }) => agency === "bea");
  return (
    <div className="sources">
      <h3>출처</h3>
      <ul>
        <li>금리 결정: 뉴욕 연준</li>
        {bls && (
          <li>
            CPI, PPI, 고용, 실업률: 미국 노동통계국 BLS
            {bls.received_at && `(${koreaTimeText(bls.received_at)}에 받음)`}
          </li>
        )}
        {bea && <li>PCE, GDP: 미국 경제분석국 BEA</li>}
        {indicators.length > 0 && <li>1년 전과 한 달 전 대비: 직접 계산</li>}
      </ul>
      {bls && (
        <p lang="en" className="notice">
          BLS.gov cannot vouch for the data or analyses derived from these data after the data have
          been retrieved from BLS.gov.
        </p>
      )}
      {bea && (
        <p lang="en" className="notice">
          This product uses the Bureau of Economic Analysis (BEA) Data API but is not endorsed or
          certified by BEA.
        </p>
      )}
      <NewYorkFedNotice />
    </div>
  );
}
