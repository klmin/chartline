import type { Comparison } from "@/lib/api/compare";

import { InfoTitle } from "../info";

const MAX_SHARE = 45; // 배경에 섞는 비율(%). 더 진하면 글자가 읽히지 않는다

/** 종목끼리 얼마나 같이 움직이는지. 계산은 서버가 한다 */
export function Correlations({
  items,
  pairs,
}: {
  items: Comparison["items"];
  pairs: Comparison["correlations"];
}) {
  if (pairs.length === 0) return null;
  const symbols = items.map(({ symbol }) => symbol);
  const find = (x: string, y: string) =>
    pairs.find(({ a, b }) => (a === x && b === y) || (a === y && b === x));
  const weeks = pairs.map((pair) => pair.weeks);
  const [least, most] = [Math.min(...weeks), Math.max(...weeks)];
  return (
    <>
      <InfoTitle title="같이 움직인 정도">
        주간 수익률의 상관계수입니다. 1에 가까우면 같은 방향으로, -1에 가까우면 반대로 움직였고, 0에
        가까우면 관계가 약합니다. 위와 같은 기간에서 두 종목이 함께 거래한{" "}
        {least === most ? most : `${least}~${most}`}주로 계산했습니다. 20주가 안 되면 비웁니다. 지난
        기간의 값이라 앞으로는 달라질 수 있습니다.
      </InfoTitle>
      <div className="scroll" role="region" aria-label="상관관계 표" tabIndex={0}>
        <table className="correlations">
          <thead>
            <tr>
              <td />
              {symbols.map(({ code, name }) => (
                <th key={code} scope="col">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {symbols.map((row) => (
              <tr key={row.code}>
                <th scope="row">{row.name}</th>
                {symbols.map(({ code }) => (
                  <Cell key={code} value={find(row.code, code)?.value} />
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/** 자기 자신이거나 값이 없으면 비운다 */
function Cell({ value }: { value: number | null | undefined }) {
  if (value === null || value === undefined) return <td>–</td>;
  const share = Math.round(Math.abs(value) * MAX_SHARE);
  const color = value > 0 ? "var(--accent)" : "light-dark(#e8590c, #ffa94d)";
  return (
    <td style={{ background: `color-mix(in srgb, ${color} ${share}%, transparent)` }}>
      {value.toFixed(2).replace("-0.00", "0.00")}
    </td>
  );
}
