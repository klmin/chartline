import type { Metadata } from "next";
import "./globals.css";

import { THEME_SCRIPT } from "@/lib/theme";

import { Providers } from "./providers";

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
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
