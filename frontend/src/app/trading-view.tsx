"use client";

import { useTheme } from "@/lib/hooks/use-theme";
import { type Widget, widgetUrl } from "@/lib/trading-view";

/** TradingView 의 위젯. 외부 스크립트를 돌리지 않고 다른 도메인의 틀만 둔다(ADR 0048) */
export function TradingView({
  widget,
  title,
  href,
}: {
  widget: Widget;
  title: string;
  /** 칸이 비었을 때도 볼 수 있는 TradingView 의 화면 */
  href: string;
}) {
  const src = widgetUrl(widget, useTheme());
  return (
    <div className={`trading-view ${widget.kind}`}>
      <iframe
        key={src} // 주소만 바꾸면 뒤로 가기 기록이 쌓인다
        src={src}
        title={title}
        loading="lazy"
        referrerPolicy="strict-origin-when-cross-origin"
        sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox"
      />
      <a href={href} target="_blank" rel="noopener nofollow">
        {title} by TradingView
      </a>
    </div>
  );
}
