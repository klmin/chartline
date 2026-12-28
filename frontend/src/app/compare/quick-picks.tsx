import Link from "next/link";

import { compareHref, MAX_COMPARED } from "@/lib/compare";
import { holdings } from "@/lib/holdings";
import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { useWatchlist } from "@/lib/hooks/use-watchlist";

import { SymbolName } from "../symbol-name";

/** 관심종목과 보유 종목을 검색하지 않고 비교에 더한다 */
export function QuickPicks({ codes, onPick }: { codes: readonly string[]; onPick: () => void }) {
  const { items: watched } = useWatchlist();
  const { value: held } = useStoredValue(holdings);
  const names = new Map<string, string>();
  for (const { code, name } of [...(watched ?? []), ...(held ?? [])]) {
    // 이름을 찾지 못한 채 저장한 종목은 이름 자리에 코드가 있다
    if ((names.get(code) ?? code) === code) names.set(code, name);
  }
  const rest = [...names].filter(([code]) => !codes.includes(code));
  if (rest.length === 0 || codes.length >= MAX_COMPARED) return null;
  return (
    <ul aria-label="관심·보유 종목에서 더하기" className="quick-picks">
      {rest.map(([code, name]) => (
        <li key={code}>
          <Link
            href={compareHref([...codes, code])}
            onClick={(event) => {
              // 두 번 누르면 첫 번째에 당겨진 옆 종목이 두 번째를 받는다
              if (event.detail > 1) event.preventDefault();
              else onPick();
            }}
          >
            <SymbolName code={code} name={name} />{" "}
            <span className="visually-hidden">더하기</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
