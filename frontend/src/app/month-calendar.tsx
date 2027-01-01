"use client";

import Link from "next/link";
import { type ReactNode, useState } from "react";

import type { EconomicCalendar } from "@/lib/api/economy";
import { dayText } from "@/lib/earnings";
import { koreaTimeText } from "@/lib/fed-rates";
import { useMyEarnings } from "@/lib/hooks/use-my-earnings";
import { useKoreaToday } from "@/lib/hooks/use-today";
import {
  addMonths,
  calendarEntries,
  type Entries,
  type Entry,
  KIND_NAMES,
  monthWeeks,
} from "@/lib/month-calendar";

import { InfoTitle } from "./info";
import { SymbolName } from "./symbol-name";

const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];

type Schedule = Pick<EconomicCalendar, "releases" | "holidays" | "bea_dates_missing">;

/** 지표, 실적, 배당락일, 휴장일을 모은 월 달력과 고른 날의 일정(ADR 0057) */
export function MonthCalendar(schedule: Schedule) {
  const today = useKoreaToday();
  return today && <Month {...schedule} today={today} />;
}

function Month({ releases, holidays, bea_dates_missing, today }: Schedule & { today: string }) {
  const { earnings, dividends, loading, failed, dividendFailed, empty } = useMyEarnings();
  const [chosen, setChosen] = useState<{ month: string; day?: string }>();
  const first = today.slice(0, 7);
  const last = [first, ...holidays.map(({ day }) => day.slice(0, 7))].toSorted().at(-1)!;
  // 화면을 켜 둔 채 달이 바뀌면 지난달에 머물지 않는다
  const { month, day } = chosen && chosen.month >= first ? chosen : { month: first };
  const entries = calendarEntries({ releases, holidays }, earnings, dividends);
  const shown = day ?? (month === first ? today : undefined);
  const move = (count: number) => setChosen({ month: addMonths(month, count) });
  return (
    <section aria-label="월 달력" className="card month">
      <InfoTitle title="달력">
        지표와 금리 결정은 한국 시간의 날짜에, 나머지는 현지 날짜에 적습니다. 실적과 배당락일은
        관심종목과 보유 종목의 것입니다. 배당을 받으려면 배당락일의 전 거래일까지 사야 합니다. 국내
        종목의 배당락일은 지난 뒤에야 들어올 수 있어, 비어 있어도 없다는 뜻이 아닙니다. ETF 의
        배당락일과 국내 종목의 잠정 실적은 들어 있지 않습니다. 한국 휴장일은 공휴일로 계산한 것이라
        임시공휴일이 생기면 다를 수 있습니다.
      </InfoTitle>
      <div className="month-bar">
        <MoveButton name="이전 달" end={month <= first} onMove={() => move(-1)}>
          ‹
        </MoveButton>
        <h3 aria-live="polite">
          {Number(month.slice(0, 4))}년 {Number(month.slice(5))}월
        </h3>
        <MoveButton name="다음 달" end={month >= last} onMove={() => move(1)}>
          ›
        </MoveButton>
        <ul aria-label="색 구분">
          {KIND_NAMES.map(([kind, name]) => (
            <li key={kind} data-kind={kind}>
              {name}
            </li>
          ))}
        </ul>
      </div>
      <table>
        <thead>
          <tr>
            {WEEKDAYS.map((name) => (
              <th key={name} scope="col">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {monthWeeks(month).map((week, index) => (
            <tr key={index}>
              {week.map((date, weekday) => (
                <td key={weekday}>
                  {date && (
                    <Day
                      date={date}
                      entries={entries.get(date) ?? []}
                      today={date === today}
                      pressed={date === shown}
                      onChoose={() => setChosen({ month, day: date })}
                    />
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <Chosen day={shown} entries={entries} />
      {bea_dates_missing && <p role="status">GDP와 PCE 발표일을 받지 못해 달력에 없습니다.</p>}
      {loading && <p role="status">실적 발표일과 배당락일을 받는 중…</p>}
      {failed && (
        <p role="status">일부 종목의 실적 발표일을 받지 못했습니다. 5분 뒤 다시 시도합니다.</p>
      )}
      {dividendFailed && (
        <p role="status">일부 종목의 배당락일을 받지 못했습니다. 1시간쯤 뒤 다시 시도합니다.</p>
      )}
      {empty && (
        <p className="muted">
          관심종목이나 보유 종목을 넣으면 실적 발표일과 배당락일도 함께 보입니다.
        </p>
      )}
    </section>
  );
}

/** 끝 달에 닿아도 초점을 잃지 않게 disabled 로 끄지 않는다 */
function MoveButton({
  name,
  end,
  onMove,
  children,
}: {
  name: string;
  end: boolean;
  onMove: () => void;
  children: ReactNode;
}) {
  return (
    <button type="button" aria-label={name} aria-disabled={end} onClick={end ? undefined : onMove}>
      {children}
    </button>
  );
}

const SHOWN = 3; // 넓은 칸에 적는 수. 나머지는 globals.css 가 감춘다

function Day({
  date,
  entries,
  today,
  pressed,
  onChoose,
}: {
  date: string;
  entries: readonly Entry[];
  today: boolean;
  pressed: boolean;
  onChoose: () => void;
}) {
  const more = entries.length - SHOWN;
  const count = entries.length > 0 ? `일정 ${entries.length}개` : "일정 없음";
  return (
    <button
      type="button"
      aria-label={`${dayText(date)} ${count}`}
      aria-current={today ? "date" : undefined}
      aria-pressed={pressed}
      onClick={onChoose}
    >
      <b>{Number(date.slice(8))}</b>
      {entries.map(({ kind, short }, index) => (
        <span key={index} data-kind={kind}>
          {short}
        </span>
      ))}
      {more > 0 && <small>+{more}</small>}
    </button>
  );
}

function Chosen({ day, entries }: { day: string | undefined; entries: Entries }) {
  const items = (day && entries.get(day)) || [];
  return (
    <div className="chosen" aria-live="polite">
      {day && <h3>{dayText(day)}</h3>}
      {items.length === 0 && (
        <p className="muted">
          {day ? "일정이 없습니다." : "날짜를 누르면 그날의 일정이 보입니다."}
        </p>
      )}
      <ul>
        {items.map(({ kind, name, at, code, note }) => (
          <li key={kind + (code ?? name)} data-kind={kind}>
            {code ? (
              <Link href={{ pathname: "/chart", query: { code } }}>
                <SymbolName code={code} name={name} />
              </Link>
            ) : (
              name
            )}
            {at && <time dateTime={at}>{koreaTimeText(at).slice(-5)}</time>}
            {note && <span>{note}</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}
