"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { communityQueries } from "@/lib/api/community";

import { Account } from "./account";
import { SymbolSearch } from "./symbol-search";
import { ThemeButton } from "./theme-button";

/** 더하려면 화면 폴더를 만들고 여기에 한 줄을 넣는다. 펼치는 메뉴는 휴대폰과 자판에서 쓰기 어려워 두지 않는다 */
const MENU = [
  { href: "/", label: "시황" },
  { href: "/sectors", label: "업종" },
  { href: "/ranking", label: "순위" },
  { href: "/calendar", label: "경제 일정" },
  { href: "/risk", label: "위험 지표" },
  { href: "/compare", label: "종목 비교" },
] as const;
const COMMUNITY = { href: "/community", label: "커뮤니티" } as const;

/** 고른 뒤에도 초점이 남으면 휴대폰에서 자판이 차트를 가린다 */
const leaveInput = () => {
  if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
};

/** 모든 화면 위의 메뉴와 종목 검색. 비교 화면에는 비교에 넣을 종목을 찾는 칸이 따로 있어 검색을 두지 않는다 */
export function TopBar() {
  const path = usePathname();
  const { data: community } = useQuery(communityQueries.info);
  const menu = community?.enabled ? [...MENU, COMMUNITY] : MENU;
  const comparing = path.startsWith("/compare");
  return (
    <div className="top-bar">
      <Link href="/" className="brand">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M3 17 9 11l4 4 8-9" />
        </svg>
        chartline
      </Link>
      <nav aria-label="메뉴">
        {menu.map(({ href, label }) => (
          <Link
            key={href}
            href={href}
            aria-current={
              (href === "/" ? path === href : path.startsWith(href)) ? "page" : undefined
            }
          >
            {label}
          </Link>
        ))}
      </nav>
      {/* 이 바는 화면을 옮겨도 남는다. 화면마다 새 검색 칸을 두어 친 글자와 열린 목록을 넘기지 않는다.
          메뉴의 화면끼리는 같은 칸을 둔다. 새로 두면 누른 메뉴에서 초점을 뺏는다(검색 칸이 없던 비교 화면에서 올 때는 새로 둔다) */}
      {!comparing && (
        <SymbolSearch
          key={menu.some(({ href }) => href === path) ? "/" : path}
          autoFocus={path === "/"}
          onPick={leaveInput}
        />
      )}
      <Account />
      <ThemeButton />
    </div>
  );
}
