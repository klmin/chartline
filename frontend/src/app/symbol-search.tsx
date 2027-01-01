"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { type ComponentProps, type KeyboardEvent, useEffect, useId, useRef, useState } from "react";

import { ApiError } from "@/lib/api/client";
import { SYMBOL_QUERY_MAX, symbolQueries, type MarketSymbol } from "@/lib/api/symbols";
import { useDebouncedValue } from "@/lib/hooks/use-debounced-value";
import { useRecentSymbols } from "@/lib/hooks/use-recent-symbols";
import { recentSymbols } from "@/lib/recent-symbols";
import { codeText } from "@/lib/symbol-name";

import { SymbolName } from "./symbol-name";

const KIND_LABEL: Record<MarketSymbol["kind"], string> = {
  stock: "주식",
  etf: "ETF",
  index: "지수",
  future: "선물",
  currency: "환율",
  crypto: "코인",
};

type Option = Pick<MarketSymbol, "code" | "name"> & { note?: string };

const toOption = ({ code, name, market, kind }: MarketSymbol): Option => ({
  code,
  name,
  note: `${market} · ${KIND_LABEL[kind]}`,
});

/** 키를 누르면 글자가 들어가거나 값이 골라지는 곳. 지표 단추(checkbox)는 아니다 */
const TYPING = "input:not([type=checkbox], [type=radio]), textarea, select, [contenteditable]";

const chartHref = (code: string) => ({ pathname: "/chart", query: { code } });

/**
 * 종목 검색. 입력하는 동안 아래에 후보를 띄우고, 입력이 비어 있으면 최근 본 종목을 띄운다.
 * 초점은 입력 칸에 두고 고른 후보만 바꾼다(WAI-ARIA combobox).
 */
export function SymbolSearch({
  debounceMs = 250,
  hrefOf = chartHref,
  onPick,
  autoFocus = true,
}: {
  debounceMs?: number;
  /** 고른 종목으로 갈 주소 */
  hrefOf?: (code: string) => ComponentProps<typeof Link>["href"];
  onPick?: () => void;
  autoFocus?: boolean;
}) {
  const [input, setInput] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState<string>(); // 방향키로 고른 후보의 코드
  const id = useId();
  const root = useRef<HTMLElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const typed = input.trim();
  const query = useDebouncedValue(typed, debounceMs);
  const { data, error, isPlaceholderData } = useQuery({
    ...symbolQueries.search(query),
    enabled: query.length > 0,
    placeholderData: (previous) => previous, // 글자를 칠 때마다 목록이 깜빡이지 않게 한다
  });
  const recent = useRecentSymbols();

  const searching = typed.length > 0;
  const options: readonly Option[] = searching ? (error ? [] : (data ?? []).map(toOption)) : recent;
  // 앞서 친 글자의 결과가 남아 있는 동안에는 방향키로 고르거나 엔터로 열지 않는다
  const settled = searching && query === typed && !isPlaceholderData;
  const index = options.findIndex(({ code }) => code === active);
  const optionId = (at: number) => `${id}-${at}`;

  const move = (step: 1 | -1) => {
    setOpen(true);
    if (!open || options.length === 0 || (searching && !settled)) return;
    const from = index < 0 && step < 0 ? 0 : index;
    const next = (from + step + options.length) % options.length;
    setActive(options[next]?.code);
    document.getElementById(optionId(next))?.scrollIntoView?.({ block: "nearest" });
  };
  const close = () => {
    setOpen(false);
    setActive(undefined);
  };
  // 초점을 잃은 것만으로는 닫지 않는다 — 휴대폰에서 자판을 내려도 초점이 빠진다
  useEffect(() => {
    if (!open) return;
    const onPress = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) close();
    };
    document.addEventListener("pointerdown", onPress);
    return () => document.removeEventListener("pointerdown", onPress);
  }, [open]);
  // "/" 로 바로 찾는다. 글자를 넣는 칸에서는 그냥 글자다
  useEffect(() => {
    const onSlash = (event: globalThis.KeyboardEvent) => {
      if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
      if (event.isComposing || (event.target instanceof Element && event.target.matches(TYPING)))
        return;
      if (document.fullscreenElement) return; // 차트만 보이고 검색 칸은 가려져 있다
      event.preventDefault();
      inputRef.current?.focus();
      setOpen(true);
    };
    document.addEventListener("keydown", onSlash);
    return () => document.removeEventListener("keydown", onSlash);
  }, []);
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.nativeEvent.isComposing) return; // 한글을 조합하는 중의 엔터는 글자를 확정하는 것이다
    if (event.key === "ArrowDown") move(1);
    else if (event.key === "ArrowUp") move(-1);
    else if (event.key === "Enter" && open) {
      // 골라 둔 후보가 새 결과에서 사라졌으면 다른 종목을 대신 열지 않는다
      const target = active === undefined && settled ? 0 : index;
      document.getElementById(optionId(target))?.click(); // 누른 것과 같은 길로 간다
    } else return;
    event.preventDefault();
  };

  return (
    <section
      ref={root}
      className="symbol-search"
      onBlur={({ currentTarget, relatedTarget }) => {
        if (relatedTarget && !currentTarget.contains(relatedTarget)) close(); // Tab 으로 나갔다
      }}
      onKeyDown={(event) => {
        if (event.key !== "Escape" || !open || event.nativeEvent.isComposing) return;
        event.preventDefault();
        close();
        inputRef.current?.focus();
      }}
    >
      <input
        ref={inputRef}
        type="search"
        role="combobox"
        aria-label="종목 검색"
        aria-keyshortcuts="/"
        aria-autocomplete="list"
        aria-expanded={open && options.length > 0}
        aria-controls={id}
        aria-activedescendant={open && index >= 0 ? optionId(index) : undefined}
        placeholder="종목 이름 또는 코드 (삼성전자, AAPL)"
        autoComplete="off"
        value={input}
        maxLength={SYMBOL_QUERY_MAX}
        onChange={(event) => {
          setInput(event.target.value);
          setActive(undefined);
          setOpen(true);
        }}
        onClick={() => setOpen(true)}
        onKeyDown={onKeyDown}
        autoFocus={autoFocus}
      />
      <kbd aria-hidden>/ 키로 검색</kbd>
      {open && (searching || recent.length > 0) && (
        // 누르는 순간 입력 칸의 초점이 빠져 목록이 먼저 닫히지 않게 한다
        <div className="popup" onMouseDown={(event) => event.preventDefault()}>
          {!searching && (
            <p>
              <small>최근 본 종목</small>
              <button
                type="button"
                onClick={() => {
                  recentSymbols.update(() => []);
                  close();
                  inputRef.current?.focus(); // 이 단추는 목록과 함께 사라진다
                }}
              >
                모두 지우기
              </button>
            </p>
          )}
          {searching && <SearchStatus error={error} found={data?.length} settled={settled} />}
          <div role="listbox" id={id} aria-label={searching ? "검색 결과" : "최근 본 종목"}>
            {options.map(({ code, name, note }, at) => (
              <Link
                key={code}
                id={optionId(at)}
                role="option"
                aria-selected={at === index}
                tabIndex={-1}
                href={hrefOf(code)}
                onClick={() => {
                  // 같은 화면에 머물 수도 있다(종목 비교)
                  setInput("");
                  close();
                  onPick?.();
                }}
              >
                <SymbolName
                  code={code}
                  name={name}
                  note={[codeText(code), note].filter(Boolean).join(" · ")}
                />
              </Link>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

/** 보일 후보가 없을 때의 이유 */
function SearchStatus({
  error,
  found,
  settled,
}: {
  error: Error | null;
  found: number | undefined;
  settled: boolean;
}) {
  if (error)
    return <p role="alert">{error instanceof ApiError ? error.message : "검색하지 못했습니다"}</p>;
  if (found) return null;
  if (!settled || found === undefined) return <p role="status">검색 중…</p>;
  return (
    <p role="status">
      찾는 종목이 없습니다. 영문 이름이나 티커(NVDA), 국내 종목은 6자리 코드(005930)로도 찾을 수
      있습니다.
    </p>
  );
}
