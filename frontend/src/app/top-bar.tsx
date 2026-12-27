"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { SymbolSearch } from "./symbol-search";
import { ThemeButton } from "./theme-button";

const MENU = [
  { href: "/", label: "시황" },
  { href: "/compare", label: "종목 비교" },
] as const;

/** 모든 화면 위의 메뉴와 종목 검색. 비교 화면에는 비교에 넣을 종목을 찾는 칸이 따로 있어 검색을 두지 않는다 */
export function TopBar() {
  const path = usePathname();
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
        {MENU.map(({ href, label }) => (
          <Link
            key={href}
            href={href}
            aria-current={
              (href === "/" ? path === "/" : path.startsWith(href)) ? "page" : undefined
            }
          >
            {label}
          </Link>
        ))}
      </nav>
      {!comparing && <SymbolSearch autoFocus={path === "/"} />}
      <ThemeButton />
    </div>
  );
}
