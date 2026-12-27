"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { ApiError } from "@/lib/api/client";
import { SYMBOL_QUERY_MAX, symbolQueries, type MarketSymbol } from "@/lib/api/symbols";
import { useDebouncedValue } from "@/lib/hooks/use-debounced-value";

const KIND_LABEL: Record<MarketSymbol["kind"], string> = {
  stock: "주식",
  etf: "ETF",
  index: "지수",
  future: "선물",
  currency: "환율",
  crypto: "코인",
};

export function SymbolSearch({ debounceMs = 250 }: { debounceMs?: number }) {
  const [input, setInput] = useState("");
  const query = useDebouncedValue(input.trim(), debounceMs);
  const { data, error, isFetching } = useQuery({
    ...symbolQueries.search(query),
    enabled: query.length > 0,
  });

  return (
    <section>
      <input
        type="search"
        aria-label="종목 검색"
        placeholder="종목 이름 또는 코드 (삼성전자, 엔비디아, AAPL, WTI)"
        value={input}
        maxLength={SYMBOL_QUERY_MAX}
        onChange={(event) => setInput(event.target.value)}
        autoFocus
      />
      {query && <SearchResult symbols={data} error={error} loading={isFetching && !data} />}
    </section>
  );
}

function SearchResult({
  symbols,
  error,
  loading,
}: {
  symbols: MarketSymbol[] | undefined;
  error: Error | null;
  loading: boolean;
}) {
  if (error)
    return <p role="alert">{error instanceof ApiError ? error.message : "검색하지 못했습니다"}</p>;
  if (loading || !symbols) return <p>검색 중…</p>;
  if (symbols.length === 0)
    return (
      <p>
        찾는 종목이 없습니다. 영문 이름이나 티커(NVDA), 국내 종목은 6자리 코드(005930)로도 찾을 수
        있습니다.
      </p>
    );
  return (
    <ul aria-label="검색 결과">
      {symbols.map((s) => (
        <li key={s.code}>
          <Link href={{ pathname: "/chart", query: { code: s.code } }}>
            <strong>{s.name}</strong> <span>{s.code}</span>{" "}
            <small>
              {s.market} · {KIND_LABEL[s.kind]}
            </small>
          </Link>
        </li>
      ))}
    </ul>
  );
}
