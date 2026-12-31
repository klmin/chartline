import type { VisitStats } from "@/lib/api/visits";

import styles from "./admin.module.css";

const shortDay = (day: string) => `${Number(day.slice(5, 7))}/${Number(day.slice(8))}`;

/** 날짜별 방문자 막대. 정확한 값과 화면 수는 막대에 대거나 표를 펴서 본다 */
export function DailyVisitors({ days }: { days: VisitStats["days"] }) {
  const most = Math.max(...days.map(({ visitors }) => visitors), 1);
  return (
    <>
      <h2>날짜별 방문자</h2>
      <div className={styles.chart} aria-hidden="true">
        <span className="muted">{most.toLocaleString()}명</span>
        <div className={styles.bars}>
          {days.map(({ day, visitors, views }) => (
            <div key={day}>
              <i style={{ height: `${(visitors / most) * 100}%` }} />
              <span className={styles.tip}>
                <b>{shortDay(day)}</b> 방문자 {visitors.toLocaleString()}
                <br />
                화면 수 {views.toLocaleString()}
              </span>
            </div>
          ))}
        </div>
        <div className={styles.ends}>
          <span>{shortDay(days[0]!.day)}</span>
          <span>{shortDay(days.at(-1)!.day)}</span>
        </div>
      </div>
      <details>
        <summary>표로 보기</summary>
        <table>
          <thead>
            <tr>
              <th scope="col">날짜</th>
              <th scope="col">방문자</th>
              <th scope="col">화면 수</th>
            </tr>
          </thead>
          <tbody>
            {days.toReversed().map(({ day, visitors, views }) => (
              <tr key={day}>
                <th scope="row">{day}</th>
                <td>{visitors.toLocaleString()}</td>
                <td>{views.toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </>
  );
}
