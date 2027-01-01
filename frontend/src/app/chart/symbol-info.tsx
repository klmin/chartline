import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { ApiError } from "@/lib/api/client";
import { dividendQueries } from "@/lib/api/dividends";
import type { Earnings } from "@/lib/api/earnings";
import { rankingQueries, type SymbolProfile } from "@/lib/api/ranking";
import { daysLeftText } from "@/lib/earnings";
import { timeText } from "@/lib/market-overview";
import { amountText, outsideLinks, rankText, sharesText } from "@/lib/ranking";
import { countryOf } from "@/lib/symbol-name";

import { Info } from "../info";

const UNKNOWN = <span className="muted">제공되지 않음</span>;

/** 주식의 회사 값(ADR 0042). 52주 최고·최저는 차트 위에 있어 여기에 두지 않는다 */
export function SymbolInfo({
  code,
  to,
  next,
  earningsFailed,
}: {
  code: string;
  /** 차트와 같은 끝 날짜. 배당 칸과 같은 응답을 쓴다 */
  to: string;
  /** 받는 중이면 undefined, 예정이 없으면 null */
  next: Earnings["next"] | undefined;
  earningsFailed: boolean;
}) {
  const country = countryOf(code);
  const listed = country === "US" || country === "KR";
  const profile = useQuery({ ...rankingQueries.profile(code), enabled: listed });
  // 국내 배당수익률은 확인한 출처가 없어 여기에 올리지 않는다
  const dividends = useQuery({ ...dividendQueries.paid(code, to), enabled: country === "US" });
  const { data } = profile;
  if (!listed && !next && !earningsFailed) return null;
  // 받는 동안 "제공되지 않음"이라고 하지 않는다
  const text = (value: ReactNode) => value ?? (profile.isPending ? "…" : UNKNOWN);
  const { trailing_yield, trailing } = dividends.data ?? {};
  const rank = data && rankText(data);
  return (
    <section aria-label="종목 정보" className="card symbol-info">
      <dl>
        {listed && (
          <Item name="시가총액">
            {text(data?.market_cap && amountText(data.market_cap, data.currency))}
            {rank && (
              <small>
                {country === "US" ? "미국" : "국내"} {rank}
              </small>
            )}
          </Item>
        )}
        {country === "US" && (
          <>
            <Item name="PER">{text(data?.per && `${data.per.toFixed(1)}배`)}</Item>
            <Item name="배당수익률">
              {trailing_yield != null
                ? `${(trailing_yield * 100).toFixed(2)}%`
                : dividends.isPending
                  ? "…"
                  : dividends.data && !trailing
                    ? "배당 없음"
                    : UNKNOWN}
            </Item>
          </>
        )}
        <Item name="다음 실적 발표">
          {next ? (
            <>
              {next.date}
              {next.estimated && "(예상)"}
              <small>{daysLeftText(next.days_left)}</small>
            </>
          ) : earningsFailed ? (
            "받지 못했습니다"
          ) : next === undefined ? (
            "…"
          ) : (
            UNKNOWN
          )}
        </Item>
      </dl>
      {listed && <Status country={country} profile={data} error={profile.error} />}
      {listed && (
        <details>
          <summary>더 보기</summary>
          <dl>
            {country === "US" && (
              <Item name="PBR">{text(data?.pbr && `${data.pbr.toFixed(1)}배`)}</Item>
            )}
            <Item name="상장주식수">{text(data?.shares && sharesText(data.shares))}</Item>
          </dl>
          <p>
            {outsideLinks(code).map(({ label, href }) => (
              <a key={label} href={href} target="_blank" rel="noreferrer">
                {label}
              </a>
            ))}
          </p>
          {country === "US" && data?.pbr && (
            <p className="muted">외국 회사의 PBR 은 맞지 않을 수 있습니다.</p>
          )}
        </details>
      )}
    </section>
  );
}

function Item({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{children}</dd>
    </div>
  );
}

/** 기준 시각과 출처. 받지 못했으면 그 까닭 */
function Status({
  country,
  profile,
  error,
}: {
  country: "US" | "KR";
  profile: SymbolProfile | undefined;
  error: Error | null;
}) {
  const missing =
    error instanceof ApiError && error.status === 503
      ? "국내 시가총액은 서버에 공공데이터포털 인증키가 있어야 보입니다."
      : "시가총액과 상장주식수를 받지 못했습니다. 잠시 뒤 다시 열어 보세요.";
  return (
    <p className="muted">
      {profile
        ? `${country === "US" ? "지연 시세 " : ""}${timeText(profile.at)} · 출처 ${profile.source}`
        : error && missing}
      {profile?.stale && " · 새로 받지 못해 마지막으로 받은 값입니다"}
      <Info about="종목 정보">
        {country === "US" ? (
          <>
            <p>
              PER 은 최근 12개월 이익, 배당수익률은 최근 1년 배당으로 계산한 값입니다. 적자면 PER
              이, 순자산이 마이너스면 PBR 이 없습니다.
            </p>
            <p>
              외국 회사는 주식 여러 주를 묶어 상장하기도 해 PBR 이 맞지 않을 수 있습니다. 순자산을
              달러로 적지 않는 회사는 뺐습니다.
            </p>
            <p>
              시가총액 순위는 같은 회사의 주식을 하나로 세고, 미국에 상장한 외국 회사도 넣습니다.
            </p>
          </>
        ) : (
          <>
            <p>시가총액은 하루 한 번 나오고, 우선주는 보통주와 따로 셉니다.</p>
            <p>
              PER, PBR, ROE 는 정기보고서를 받을 수 있는 종목이면 &lsquo;실적&rsquo; 칸에 나옵니다.
            </p>
          </>
        )}
      </Info>
    </p>
  );
}
