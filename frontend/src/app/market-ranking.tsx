"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { useState } from "react";

import { ApiError } from "@/lib/api/client";
import { type Ranking, type RankingQuery, rankingQueries } from "@/lib/api/ranking";
import { changeText, timeText, TREND_COLORS } from "@/lib/market-overview";
import { formatPrice, pricePrecision } from "@/lib/price-lines";
import { valueText } from "@/lib/ranking";
import { tickerText } from "@/lib/symbol-name";
import { cssColor } from "@/lib/theme";

import { InfoTitle } from "./info";
import { SymbolName } from "./symbol-name";

const MARKETS: Record<RankingQuery["market"], string> = { us: "미국", kr: "국내" };
const ORDERS: Record<RankingQuery["by"], string> = {
  turnover: "거래대금",
  volume: "거래량",
  market_cap: "시가총액",
};
const SHOWN = 50; // 먼저 보이는 수

const keyOf = <K extends string>(names: Record<K, string>, asked: string | null, first: K) =>
  asked !== null && Object.hasOwn(names, asked) ? (asked as K) : first;

/** 거래량·거래대금·시가총액 순위(ADR 0042). 고른 것은 주소에 남겨 차트에서 돌아와도 그대로다 */
export function MarketRanking() {
  const path = usePathname();
  const params = useSearchParams();
  const market = keyOf(MARKETS, params.get("market"), "us");
  const by = keyOf(ORDERS, params.get("by"), "turnover");
  const { data, error, errorUpdateCount } = useQuery(rankingQueries.list({ market, by }));
  const failed = error !== null || (!data && errorUpdateCount > 0);
  const unavailable = error instanceof ApiError && error.status === 503;
  const select = (query: RankingQuery) =>
    window.history.replaceState(null, "", `${path}?${new URLSearchParams(query)}`);
  return (
    <section aria-label="종목 순위" className="card">
      <InfoTitle title={`${MARKETS[market]} ${ORDERS[by]} 순위`}>
        <About market={market} by={by} />
      </InfoTitle>
      <div className="tools">
        <Choices
          label="시장"
          names={MARKETS}
          chosen={market}
          onChoose={(market) => select({ market, by })}
        />
        <Choices
          label="순위 기준"
          names={ORDERS}
          chosen={by}
          onChoose={(by) => select({ market, by })}
        />
      </div>
      {unavailable ? (
        <p role="status">
          국내 순위는 아직 볼 수 없습니다. 서버에 공공데이터포털 인증키가 있어야 합니다.
        </p>
      ) : (
        failed && (
          <p role="alert">
            순위를 {data ? "새로 " : ""}받지 못했습니다. 2분마다 다시 시도합니다.
            {data && " 아래는 마지막으로 받은 값입니다."}
          </p>
        )
      )}
      {!data && !failed && <p>불러오는 중…</p>}
      {data && <Table key={`${market} ${by}`} ranking={data} />}
    </section>
  );
}

function Choices<K extends string>({
  label,
  names,
  chosen,
  onChoose,
}: {
  label: string;
  names: Record<K, string>;
  chosen: K;
  onChoose: (key: K) => void;
}) {
  return (
    <div role="group" aria-label={label} className="segments">
      {(Object.keys(names) as K[]).map((key) => (
        <button key={key} type="button" aria-pressed={key === chosen} onClick={() => onChoose(key)}>
          {names[key]}
        </button>
      ))}
    </div>
  );
}

function Table({ ranking }: { ranking: Ranking }) {
  const [all, setAll] = useState(false);
  const { market, by, source, at, stale, items } = ranking;
  const approximate = market === "us" && by === "turnover";
  return (
    <>
      <p className="muted">
        {market === "us"
          ? `${timeText(at)} 기준 지연 시세(많게는 20분 늦습니다)`
          : `${at} 하루 시세`}
        {` · 출처 ${source}`}
        {market === "kr" && "(공공데이터포털)"}
      </p>
      <p className="muted">
        {approximate && "거래대금은 어림값이라 급등락한 종목은 실제와 많이 다를 수 있습니다. "}
        순위는 매매 신호가 아닙니다.
      </p>
      {stale && <p role="status">새 값을 받지 못해 마지막으로 받은 순위를 보입니다.</p>}
      <table>
        <thead>
          <tr>
            <th scope="col">순위</th>
            <th scope="col">종목</th>
            <th scope="col">{market === "us" ? "현재가" : "종가"}</th>
            <th scope="col">등락률</th>
            <th scope="col">
              {ORDERS[by]}
              {approximate && <small>어림</small>}
            </th>
          </tr>
        </thead>
        <tbody>
          {(all ? items : items.slice(0, SHOWN)).map((item) => (
            <Row key={item.code} item={item} value={valueText(ranking, item.value)} />
          ))}
        </tbody>
      </table>
      {items.length > SHOWN && (
        <button type="button" aria-expanded={all} onClick={() => setAll((on) => !on)}>
          {all ? `${SHOWN}위까지만 보기` : `${items.length - SHOWN}개 더 보기`}
        </button>
      )}
    </>
  );
}

function Row({ item, value }: { item: Ranking["items"][number]; value: string }) {
  const { rank, code, name, price, change_rate, others } = item;
  const quote = { price, change: null, change_rate, at: "" };
  const change = changeText("price", quote);
  const color = change ? TREND_COLORS[change.trend] : undefined;
  const ticker = [tickerText(code), ...others].join(", ");
  return (
    <tr>
      <td>{rank}</td>
      <th scope="row">
        <Link href={{ pathname: "/chart", query: { code } }}>
          <SymbolName code={code} name={name} note={ticker} />
        </Link>
      </th>
      <td>{formatPrice(price, pricePrecision(code))}</td>
      <td style={{ color: color && cssColor(color) }}>{change?.text ?? "–"}</td>
      <td>{value}</td>
    </tr>
  );
}

function About({ market, by }: RankingQuery) {
  if (market === "kr")
    return (
      <>
        <p>코스피와 코스닥의 주식입니다. ETF 와 코넥스는 넣지 않았습니다.</p>
        <p>하루 한 번, 다음 영업일 오후에 나오는 값입니다.</p>
        {by === "market_cap" && <p>우선주는 보통주와 따로 셉니다.</p>}
      </>
    );
  return (
    <>
      <p>
        나스닥, 뉴욕, 아메리칸 거래소의 1달러 이상인 주식입니다. ETF 와 시가총액을 모르는 종목은
        넣지 않았습니다. 비공식 시세라 틀릴 수 있습니다.
      </p>
      {by === "turnover" && (
        <p>
          거래대금은 (고가+저가+현재가)÷3 에 거래량을 곱해 어림합니다. 비슷한 종목끼리는 순서가 바뀔
          수 있습니다.
        </p>
      )}
      {by === "market_cap" && (
        <p>
          같은 회사의 주식이 여럿이면(GOOGL 과 GOOG) 거래대금이 가장 큰 하나로 셉니다. 외국 회사도
          미국에 상장했으면 회사 전체의 시가총액으로 들어갑니다.
        </p>
      )}
    </>
  );
}
