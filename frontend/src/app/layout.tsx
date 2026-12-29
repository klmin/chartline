import type { Metadata } from "next";
import "pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css";
import "./globals.css";

import { THEME_SCRIPT } from "@/lib/theme";

import { PriceAlerts } from "./price-alerts";
import { Providers } from "./providers";
import { TopBar } from "./top-bar";

export const metadata: Metadata = {
  title: "chartline",
  description: "차트 기반 금액선(지지·저항·분할매수) 분석",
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
          <PriceAlerts />
          {children}
        </Providers>
      </body>
    </html>
  );
}
