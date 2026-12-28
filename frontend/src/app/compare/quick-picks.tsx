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
  const names = new Map(
    [...(watched ?? []), ...(held ?? [])].map(({ code, name }) => [code, name]),
  );
  const rest = [...names].filter(([code]) => !codes.includes(code));
  if (rest.length === 0 || codes.length >= MAX_COMPARED) return null;
  return (
    <ul aria-label="관심·보유 종목에서 더하기" className="quick-picks">
      {rest.map(([code, name]) => (
        <li key={code}>
          <Link href={compareHref([...codes, code])} aria-label={`${name} 더하기`} onClick={onPick}>
            <SymbolName code={code} name={name} />
          </Link>
        </li>
      ))}
    </ul>
  );
}
