"use client";

import { useQuery } from "@tanstack/react-query";

import { type FedRates as Rates, ratesQueries } from "@/lib/api/rates";
import { changeText, koreaTimeText, meetingDaysText, probabilityText } from "@/lib/fed-rates";

import { InfoTitle } from "./info";

/** 미국 기준금리와 연준 일정(ADR 0040). 제공처마다 따로 받아, 못 받은 칸만 비운다 */
export function FedRates() {
  const { data, error, errorUpdateCount } = useQuery(ratesQueries.fed());
  const failed = error !== null || (!data && errorUpdateCount > 0);
  return (
    <section aria-label="미국 기준금리" className="card fed-rates">
      <InfoTitle title="미국 기준금리">
        은행끼리 하루 빌릴 때의 금리로, 미국 중앙은행(연준)이 목표 범위를 정합니다. 대출과 예금,
        채권 금리의 바탕이 됩니다.
      </InfoTitle>
      {failed && (
        <p role="alert">
          기준금리를 {data ? "새로 " : ""}받지 못했습니다. 10분마다 다시 시도합니다.
        </p>
      )}
      {!data && !failed && <p>불러오는 중…</p>}
      {data && (
        <>
          <Rate rate={data.rate} />
          <Meetings {...data} />
          <Releases releases={data.releases} />
          <News news={data.news} />
        </>
      )}
    </section>
  );
}

function Rate({ rate }: Pick<Rates, "rate">) {
  if (!rate) return <p>지금 금리를 받지 못했습니다.</p>;
  return (
    <>
      <p className="rate">
        <strong>
          {rate.low.toFixed(2)}~{rate.high.toFixed(2)}%
        </strong>{" "}
        <small>
          실제로 거래된 금리(실효금리) {rate.effective.toFixed(2)}% · {rate.day}
        </small>
      </p>
    </>
  );
}

function Meetings({
  meetings,
  outlook,
  outlook_missing,
  schedule_changed_on,
}: Pick<Rates, "meetings" | "outlook" | "outlook_missing" | "schedule_changed_on">) {
  const next = meetings.find(({ decides }) => decides);
  const later = meetings.filter((meeting) => meeting !== next);
  return (
    <>
      <h3>다음 금리 결정</h3>
      {next ? (
        <p>
          <b>{koreaTimeText(next.ends_at)}</b> 발표(한국 시간)
          <small>연준 회의(FOMC) {meetingDaysText(next)}, 미국 날짜</small>
        </p>
      ) : (
        <p>다음 회의 일정을 모릅니다.</p>
      )}
      {outlook && <Outlook outlook={outlook} />}
      {outlook_missing && (
        <p className="muted">인상·인하 확률은 지금 보이지 않습니다. {outlook_missing}.</p>
      )}
      {schedule_changed_on && (
        <p role="status">
          연준이 {schedule_changed_on}에 새 회의 일정을 냈습니다. 여기의 날짜는 그 전 것일 수
          있습니다.
        </p>
      )}
      {later.length > 0 && (
        <details>
          <summary>이후 회의 {later.length}번</summary>
          <ul>
            {later.map((meeting) => (
              <li key={meeting.start}>
                {meetingDaysText(meeting)}
                {!meeting.decides && <small> 금리를 정하지 않는 회의</small>}
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}

function Outlook({ outlook }: { outlook: NonNullable<Rates["outlook"]> }) {
  return (
    <>
      <table aria-label="다음 금리 결정의 어림 확률">
        <tbody>
          {outlook.outcomes.map(({ change_bp, probability }) => (
            <tr key={change_bp}>
              <th scope="row">{changeText(change_bp)}</th>
              <td>
                <meter value={probability} aria-label={changeText(change_bp)} />
              </td>
              <td>{probabilityText(probability)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted">
        선물 가격으로 직접 계산한 어림값이며 CME FedWatch 가 아닙니다. 참고값이고 매매 신호가
        아닙니다.
      </p>
      <details>
        <summary>계산 방법</summary>
        <p className="muted">
          30일 연방기금 선물({outlook.contracts.join(", ")})에는 그달 평균 금리의 예상이 담겨
          있습니다. 여기서 회의 전 {outlook.before.toFixed(3)}%, 회의 뒤 {outlook.after.toFixed(3)}%
          를 구하고, 그 차이를 이웃한 두 결과(0.25%p=25bp 단위)로만 나눴습니다. 나머지 결과가
          일어나지 않는다는 뜻은 아닙니다. 가격이 한 칸만 움직여도 2~4%p 달라져 5% 단위로 적고, 계산
          방법에 따라 10%p 넘게 다를 수 있습니다. 야후 시세, {koreaTimeText(outlook.at)}(한국 시간).
        </p>
      </details>
    </>
  );
}

function Releases({ releases }: Pick<Rates, "releases">) {
  return (
    <>
      <h3>지표 발표(한국 시간)</h3>
      {releases ? (
        <ul>
          {releases.map(({ name, at }) => (
            <li key={name}>
              {name} <span>{koreaTimeText(at)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p>발표 일정을 받지 못했습니다.</p>
      )}
      <p className="muted">소비자물가(CPI)와 고용 발표일은 들어 있지 않습니다.</p>
    </>
  );
}

function News({ news }: Pick<Rates, "news">) {
  return (
    <>
      <h3>연준 보도자료(영어)</h3>
      {news ? (
        <ul>
          {news.map(({ title, url, at }) => (
            <li key={url}>
              <a href={url} target="_blank" rel="noreferrer" lang="en">
                {title}
              </a>
              <span>{koreaTimeText(at)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p>보도자료를 받지 못했습니다.</p>
      )}
      <p className="muted">
        출처: 뉴욕 연준(금리), 연준(회의, 보도자료), 미국 경제분석국 BEA(지표 발표일).{" "}
        {/* 뉴욕 연준이 정한 문구다. 옮기거나 줄이지 않는다 */}
        <span lang="en">
          The Effective Federal Funds Rate data is subject to the{" "}
          <a href="https://www.newyorkfed.org/privacy/termsofuse" target="_blank" rel="noreferrer">
            Terms of Use
          </a>{" "}
          posted at newyorkfed.org. The New York Fed is not responsible for publication of the
          Effective Federal Funds Rate data by chartline, does not sanction or endorse any
          particular republication, and has no liability for your use.
        </span>
      </p>
    </>
  );
}
