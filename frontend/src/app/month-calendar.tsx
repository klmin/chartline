"use client";

import Link from "next/link";
import { type ReactNode, useState } from "react";

import type { EconomicCalendar } from "@/lib/api/economy";
import { googleCalendarUrl, icsFile } from "@/lib/calendar-export";
import { handOver } from "@/lib/download";
import { dayText } from "@/lib/earnings";
import { koreaTimeText } from "@/lib/fed-rates";
import { useMyEarnings } from "@/lib/hooks/use-my-earnings";
import { useKoreaToday } from "@/lib/hooks/use-today";
import {
  addMonths,
  calendarEntries,
  type Entry,
  KIND_NAMES,
  monthWeeks,
} from "@/lib/month-calendar";

import { PushSwitch } from "./chart/push-switch";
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
  const items = (shown && entries.get(shown)) || [];
  const upcoming = !!shown && shown >= today;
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
      <Chosen day={shown} items={items} exported={upcoming} />
      {shown && upcoming && items.length > 0 && <Export day={shown} items={items} />}
      {/* 종목을 다 지워도 켜 둔 것을 끌 수 있게 늘 둔다 */}
      <div className="schedule-push">
        <PushSwitch topic="schedule" />
      </div>
      {bea_dates_missing && <p role="status">GDP와 PCE 발표일을 받지 못해 달력에 없습니다.</p>}
      {loading && <p role="status">실적 발표일과 배당락일을 받는 중…</p>}
      {failed && (
        <p role="status">일부 종목의 실적 발표일을 받지 못했습니다. 5분 뒤 다시 시도합니다.</p>
      )}
      {dividendFailed && (
        <p role="status">일부 종목의 배당락일을 받지 못했습니다. 10분쯤 뒤 다시 시도합니다.</p>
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

function Chosen({
  day,
  items,
  exported,
}: {
  day: string | undefined;
  items: readonly Entry[];
  exported: boolean;
}) {
  return (
    <div className="chosen" aria-live="polite">
      {day && <h3>{dayText(day)}</h3>}
      {items.length === 0 && (
        <p className="muted">
          {day ? "일정이 없습니다." : "날짜를 누르면 그날의 일정이 보입니다."}
        </p>
      )}
      <ul>
        {items.map((entry) => {
          const { kind, name, at, code, note } = entry;
          return (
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
              {day && exported && (
                <a
                  href={googleCalendarUrl(day, entry)}
                  target="_blank"
                  rel="noreferrer"
                  aria-label={`${name}${note ? ` ${note}` : ""} 구글 캘린더에 추가`}
                >
                  구글 캘린더
                </a>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function Export({ day, items }: { day: string; items: readonly Entry[] }) {
  const save = () =>
    handOver(
      new File([icsFile(day, items)], `chartline-${day}.ics`, {
        type: "text/calendar;charset=utf-8",
      }),
    );
  return (
    <div className="export">
      <button type="button" onClick={() => void save()}>
        캘린더 파일 받기(.ics)
      </button>
      <p className="muted">
        애플 캘린더나 아웃룩을 쓰면 파일을 열어 이날 일정을 추가합니다. 미리 알림은 파일에만 들어
        있습니다. 나중에 날짜가 바뀌면 추가한 일정은 직접 고쳐야 합니다.
      </p>
    </div>
  );
}
