"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { economyQueries } from "@/lib/api/economy";
import { dayText, daysLeftText } from "@/lib/earnings";
import { koreaTimeText } from "@/lib/fed-rates";
import { useMyEarnings } from "@/lib/hooks/use-my-earnings";
import { useKoreaToday, useUsToday } from "@/lib/hooks/use-today";
import { calendarEntries, type Coming, comingEntries, SOON_DAYS } from "@/lib/month-calendar";

import { InfoTitle } from "./info";
import { SymbolName } from "./symbol-name";

const SHOWN = 6; // 먼저 보이는 수

/** 시황 화면에서 보는 가까운 일정. 내 종목의 것은 모두, 지표와 휴장일은 곧 올 것만 둔다. 나머지는 월 달력에 있다 */
export function ComingUp() {
  const korea = useKoreaToday();
  const us = useUsToday();
  return korea && us && <Schedule today={{ korea, us }} />;
}

function Schedule({ today }: { today: { korea: string; us: string } }) {
  const [all, setAll] = useState(false);
  const { data, isError } = useQuery(economyQueries.calendar());
  const { earnings, dividends, source, loading, failed, dividendFailed, empty } = useMyEarnings();
  // 배포하는 동안 옛 서버가 답하면 두 가지가 없다
  const { releases = [], holidays = [] } = data ?? {};
  const coming = comingEntries(calendarEntries({ releases, holidays }, earnings, dividends), today);
  const waiting = loading || (!data && !isError);
  const missing = [
    isError && !data && "지표와 휴장일",
    data?.bea_dates_missing && "GDP와 PCE 발표일",
    failed && "실적 발표일",
    (failed || dividendFailed) && "배당락일",
  ].filter(Boolean);
  return (
    <section aria-label="다가오는 일정" className="card schedule coming">
      <InfoTitle title="다가오는 일정">
        관심종목과 보유 종목의 실적 발표와 배당락일, {SOON_DAYS}일 안의 미국 지표·금리 결정과
        한국·미국 휴장일입니다. 지표는 한국 시간, 나머지는 현지 날짜이고, 미국 종목과 휴장일의 남은
        날은 미국의 오늘부터 셉니다. 배당을 받으려면 배당락일의 전 거래일까지 사야 합니다.
        &quot;예상&quot;은 회사가 확정하지 않은 날이라 바뀔 수 있습니다. 국내 종목의 잠정 실적과
        앞으로의 배당락일, ETF의 배당락일은 없을 수 있습니다.
        {source && ` 실적과 배당락일의 출처 ${source}`}
      </InfoTitle>
      {coming.length > 0 && (
        <ul>
          {(all ? coming : coming.slice(0, SHOWN)).map((item) => (
            <Item key={`${item.day} ${item.kind} ${item.code ?? item.name}`} {...item} />
          ))}
        </ul>
      )}
      {coming.length > SHOWN && (
        <button type="button" aria-expanded={all} onClick={() => setAll((on) => !on)}>
          {all ? "가까운 것만 보기" : `${coming.length - SHOWN}개 더 보기`}
        </button>
      )}
      {waiting && (
        <p role="status">일정을 받는 중…{!empty && " 종목이 많으면 10초 넘게 걸립니다."}</p>
      )}
      {!waiting && coming.length === 0 && missing.length === 0 && (
        <p>{SOON_DAYS}일 안에 일정이 없습니다.</p>
      )}
      {isError && data && (
        <p role="status">지표와 휴장일은 새로 받지 못해 전에 받은 것을 보입니다.</p>
      )}
      {missing.length > 0 && (
        <p role="status">받지 못한 것이 있습니다: {missing.join(", ")}. 잠시 뒤 다시 시도합니다.</p>
      )}
      <p>
        <Link href="/calendar">달력에서 모두 보기</Link>
      </p>
    </section>
  );
}

function Item({ day, daysLeft, kind, name, at, code, note }: Coming) {
  const when = (
    <span>
      {dayText(day)}
      {at && <time dateTime={at}> {koreaTimeText(at).slice(-5)}</time>}
      <small>{[note, daysLeftText(daysLeft)].filter(Boolean).join(" · ")}</small>
    </span>
  );
  return (
    <li data-kind={kind}>
      {code ? (
        <Link href={{ pathname: "/chart", query: { code } }}>
          <SymbolName code={code} name={name} />
          {when}
        </Link>
      ) : (
        <div>
          <span>{kind === "release" ? `미국 ${name}` : name}</span>
          {when}
        </div>
      )}
    </li>
  );
}
