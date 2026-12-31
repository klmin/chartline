"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

/** 시황판의 탭. 탭마다 주소가 있어 바로 열고 뒤로 갈 수 있다. 더하려면 화면 폴더를 만들고 여기에 한 줄을 넣는다 */
const TABS = [
  { href: "/", label: "시황" },
  { href: "/sectors", label: "업종" },
  { href: "/ranking", label: "순위" },
  { href: "/calendar", label: "경제 일정" },
] as const;

export const isMarketPath = (path: string) => TABS.some(({ href }) => href === path);

/** 화면을 옮겨도 남도록 layout 에 둔다. 누른 탭에 초점이 그대로 있다 */
export function MarketTabs() {
  const path = usePathname();
  if (!isMarketPath(path)) return null;
  return (
    <nav aria-label="시황판" className="market-tabs">
      {TABS.map(({ href, label }) => (
        <Link key={href} href={href} aria-current={href === path ? "page" : undefined}>
          {label}
        </Link>
      ))}
    </nav>
  );
}
