"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useEffectEvent, useMemo } from "react";

import { quoteQueries } from "@/lib/api/quotes";
import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { useWatchlist } from "@/lib/hooks/use-watchlist";
import { myPrices } from "@/lib/my-prices";
import {
  ALERT_CODES_MAX,
  alertsOn,
  hitText,
  markHits,
  openHits,
  showNotification,
  takeHits,
  waitingCodes,
} from "@/lib/price-alerts";

/** 어느 화면에서든 내 가격에 닿았는지 지켜보고 알린다(ADR 0033). 안내는 닫을 때까지 모든 탭에 남는다 */
export function PriceAlerts() {
  const { value: on } = useStoredValue(alertsOn);
  const { value: prices } = useStoredValue(myPrices);
  const { items: watched } = useWatchlist();
  const router = useRouter();

  const codes = useMemo(
    () =>
      on && prices
        ? waitingCodes(prices, watched ?? [])
            .slice(0, ALERT_CODES_MAX)
            .toSorted()
        : [],
    [on, prices, watched],
  );
  const { data } = useQuery({
    ...quoteQueries.symbols(codes),
    enabled: codes.length > 0,
    refetchIntervalInBackground: true, // 다른 창을 보는 동안에 필요한 알림이다
  });

  const check = useEffectEvent(async (items: NonNullable<typeof data>["items"]) => {
    const current = new Map(
      items.flatMap(({ code, quote }) => (quote ? [[code, quote.price] as const] : [])),
    );
    const hits = await takeHits(current);
    showNotification(hits, (code) => router.push(`/chart?code=${encodeURIComponent(code)}`));
  });
  useEffect(() => {
    if (data) void check(data.items);
  }, [data, prices]);

  const open = openHits(prices ?? {});
  return (
    <div role="status" aria-label="내 가격 알림" className="price-alerts">
      {open.length > 0 && (
        <ul className="card">
          {open.map((hit) => (
            <li key={`${hit.code} ${hit.item.price}`}>
              <Link href={{ pathname: "/chart", query: { code: hit.code } }}>{hitText(hit)}</Link>
              <button
                type="button"
                aria-label={`${hitText(hit)} 알림 닫기`}
                onClick={() => myPrices.update((all) => markHits(all, [hit], "closed"))}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
