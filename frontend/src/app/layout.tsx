import type { Metadata } from "next";
import Link from "next/link";
import "pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css";
import "./globals.css";

import { SITE_NAME, SITE_URL } from "@/lib/site";
import { THEME_SCRIPT } from "@/lib/theme";

import { AccountNotices } from "./account";
import { PriceAlerts } from "./price-alerts";
import { Providers } from "./providers";
import { TopBar } from "./top-bar";
import { VisitSignal } from "./visit-signal";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: { default: SITE_NAME, template: `%s | ${SITE_NAME}` },
  description: "지지선, 저항선, 분할매수 가격을 그려 주는 주식 차트",
  // 네이버 서치어드바이저의 소유 확인. 누구나 보는 값이고, 지우면 확인이 풀린다
  verification: {
    other: { "naver-site-verification": "2715358420351797a47aa200fa2d2e685ba618c4" },
  },
  appleWebApp: { title: SITE_NAME }, // 아이폰의 홈 화면에 적힐 이름
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    // data-theme 은 스크립트가 React 보다 먼저 붙인다
    <html lang="ko" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        <Providers>
          <TopBar />
          <AccountNotices />
          <PriceAlerts />
          {children}
          <footer className="site-note">
            시세는 Yahoo Finance 에서 받으며 늦거나 빠질 수 있습니다. 규칙으로 계산한 참고값이며
            투자 권유가 아닙니다. <Link href="/stocks">주요 종목</Link>
            {" · "}
            <Link href="/about">chartline 소개</Link>
            {" · "}
            <Link href="/privacy">개인정보 처리방침</Link>
            {/* 라이선스가 요구하는 NOTICE 원문과 링크. 차트 안의 로고를 끈 대신 늘 보인다 */}
            <br />
            TradingView Lightweight Charts™ Copyright (c) 2025 TradingView, Inc.{" "}
            <a href="https://www.tradingview.com/">https://www.tradingview.com/</a>
            {/* Logo.dev 가 이 링크를 확인한다. noreferrer 를 붙이면 인정하지 않는다(ADR 0041) */}
            {process.env.NEXT_PUBLIC_LOGO_DEV_KEY && (
              <>
                <br />
                회사 로고: <a href="https://logo.dev">Logo.dev</a>
              </>
            )}
          </footer>
          <VisitSignal />
        </Providers>
      </body>
    </html>
  );
}
