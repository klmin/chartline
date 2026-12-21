import { useQuery } from "@tanstack/react-query";

import { formulaQueries } from "@/lib/api/formulas";
import {
  byPriceDesc,
  defaultRef,
  formatPrice,
  formulaText,
  LINE_KINDS,
  type PriceLine,
  SR_FORMULA,
} from "@/lib/price-lines";

/** 금액선 목록과 계산 근거. 금액선은 참고값이다(AGENTS.md 표시 항목) */
export function LinesPanel({
  lines,
  precision,
}: {
  lines: readonly PriceLine[];
  precision: number;
}) {
  const basis = lines[0];
  return (
    <section aria-label="지지·저항선">
      <h2>지지·저항선</h2>
      {basis ? (
        <>
          <p>
            {basis.as_of} 종가까지 확정된 봉 기준(장중인 오늘 봉은 뺀다) · 계산{" "}
            {formulaText(basis.formula)}
          </p>
          <table>
            <thead>
              <tr>
                <th scope="col">가격</th>
                <th scope="col">종류</th>
                <th scope="col">반응</th>
                <th scope="col">첫 반응</th>
                <th scope="col">마지막 반응</th>
                <th scope="col">확정</th>
              </tr>
            </thead>
            <tbody>
              {byPriceDesc(lines).map((line) => (
                <tr key={`${line.kind}-${line.price}`}>
                  <td>{formatPrice(line.price, precision)}</td>
                  <td style={{ color: LINE_KINDS[line.kind].color }}>
                    {LINE_KINDS[line.kind].label}
                  </td>
                  <td>{line.touches}회</td>
                  <td>{line.first_touch}</td>
                  <td>{line.last_touch}</td>
                  <td>{line.valid_from}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      ) : (
        <NoLines />
      )}
      <p>
        <small>
          금액선은 과거 고점·저점에서 계산한 참고값이며 매매 신호가 아닙니다. 가격은 기준 봉까지
          묶인 반응의 평균입니다.
        </small>
      </p>
    </section>
  );
}

/** 선이 없어도 어떤 조건으로 계산했는지 보여 준다(응답에 근거가 없어 계산식 목록의 기본값을 쓴다) */
function NoLines() {
  const { data } = useQuery({ ...formulaQueries.all() });
  const formula = data?.find((f) => f.name === SR_FORMULA);
  return (
    <p>
      조건에 맞는 선이 없습니다(반응 횟수가 모자라거나 봉이 부족하다).
      {formula && <> 계산 {formulaText(defaultRef(formula))}</>}
    </p>
  );
}
