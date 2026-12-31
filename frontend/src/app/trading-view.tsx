"use client";

import { useSyncExternalStore } from "react";

import { useTheme } from "@/lib/hooks/use-theme";
import { chartUrl } from "@/lib/trading-view";

const never = () => () => {};

/** TradingView 의 차트. 외부 스크립트를 돌리지 않고 다른 도메인의 틀만 둔다(ADR 0048) */
export function TradingView({
  symbol,
  title,
  href,
}: {
  symbol: string;
  title: string;
  /** 칸이 비었을 때도 볼 수 있는 TradingView 의 화면 */
  href: string;
}) {
  const src = chartUrl(symbol, useTheme());
  // 미리 만든 HTML 은 테마를 모른다. 거기에 틀을 넣으면 어두운 화면에서 두 번 부른다
  const ready = useSyncExternalStore(
    never,
    () => true,
    () => false,
  );
  return (
    <div className="trading-view">
      <div>
        {ready && (
          <iframe
            key={src} // 주소만 바꾸면 뒤로 가기 기록이 쌓인다
            src={src}
            title={title}
            loading="lazy"
            referrerPolicy="strict-origin-when-cross-origin"
            sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox"
          />
        )}
      </div>
      <a href={href} target="_blank" rel="noopener nofollow">
        {title} by TradingView
      </a>
    </div>
  );
}
