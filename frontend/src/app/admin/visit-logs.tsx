import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { errorMessage } from "@/lib/api/error-message";
import { visitQueries } from "@/lib/api/visits";

import styles from "./admin.module.css";
import { countryName, pageName, sourceName } from "./names";

const time = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul",
  month: "numeric",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});

/** IP 가 든 접속 기록. 새 기록이 들어와도 보던 쪽이 밀리지 않게 번호로 넘긴다 */
export function VisitLogs() {
  const [visited, setVisited] = useState<number[]>([]); // 지금까지 넘긴 쪽의 시작 번호
  const { data, error, isPlaceholderData } = useQuery(visitQueries.logs(visited.at(-1)));
  const next = data?.next_before;
  return (
    <section aria-label="접속 기록" className="card">
      <h2>접속 기록</h2>
      <p className="muted">30일이 지나면 지웁니다. IP 는 개인정보이니 다른 곳에 옮기지 않습니다.</p>
      {error ? (
        <p role="alert">{errorMessage(error, "접속 기록을 불러오지 못했습니다")}</p>
      ) : !data ? (
        <p>불러오는 중…</p>
      ) : data.items.length === 0 ? (
        <p className="muted">아직 없습니다.</p>
      ) : (
        <div className="scroll" role="region" aria-label="접속 기록 표" tabIndex={0}>
          <table className={styles.logs}>
            <thead>
              <tr>
                <th scope="col">시각</th>
                <th scope="col">IP</th>
                <th scope="col">화면</th>
                <th scope="col">유입</th>
                <th scope="col">나라</th>
                <th scope="col">기기</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((log) => (
                <tr key={log.id}>
                  <td>{time.format(new Date(log.at))}</td>
                  <td>{log.ip}</td>
                  <td>{pageName(log.path)}</td>
                  <td>{log.source === null ? "–" : sourceName(log.source)}</td>
                  <td>{countryName(log.country)}</td>
                  <td>
                    {log.device}, {log.browser}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {(visited.length > 0 || next) && (
        <nav aria-label="접속 기록 쪽" className={styles.pages}>
          <button
            type="button"
            disabled={visited.length === 0}
            onClick={() => setVisited((pages) => pages.slice(0, -1))}
          >
            이전
          </button>
          <span className="muted">{visited.length + 1}쪽</span>
          <button
            type="button"
            disabled={!next || isPlaceholderData}
            onClick={() => next && setVisited((pages) => [...pages, next])}
          >
            다음
          </button>
        </nav>
      )}
    </section>
  );
}
