import { useQuery } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";

import { feedQueries } from "@/lib/api/feeds";
import { timeText } from "@/lib/market-overview";
import { countryOf } from "@/lib/symbol-name";

type Kind = "filings" | "news";
const NAMES: Record<Kind, string> = { filings: "공시", news: "뉴스" };

/** 주식의 공시와 뉴스(ADR 0050). 서버에 키가 있는 것만 보이고 하나도 없으면 자리를 차지하지 않는다 */
export function SymbolFeeds({ code }: { code: string }) {
  const { data: info } = useQuery(feedQueries.info);
  const [chosen, setChosen] = useState<Kind>();
  const kinds = (["filings", "news"] as const).filter((kind) =>
    kind === "filings" ? info?.filings && countryOf(code) === "KR" : info?.news,
  );
  if (kinds.length === 0) return null;
  // 뉴스는 하루 한도가 있어 누를 때만 부른다
  const shown = chosen ?? kinds.find((kind) => kind === "filings");
  return (
    <section aria-label="공시와 뉴스" className="card feeds">
      <h2>{kinds.map((kind) => NAMES[kind]).join("·")}</h2>
      <div role="group" aria-label="볼 것" className="segments">
        {kinds.map((kind) => (
          <button
            key={kind}
            type="button"
            aria-pressed={kind === shown}
            onClick={() => setChosen(kind)}
          >
            {shown ? NAMES[kind] : `${NAMES[kind]} 보기`}
          </button>
        ))}
      </div>
      {shown === "filings" && <FilingList code={code} />}
      {shown === "news" && <NewsList code={code} />}
    </section>
  );
}

function FilingList({ code }: { code: string }) {
  const { data, error } = useQuery(feedQueries.filings(code));
  if (!data) return <Waiting failed={error !== null} what="공시를" />;
  return (
    <>
      {data.items.length === 0 && <p className="muted">최근 1년 동안 낸 공시가 없습니다.</p>}
      <ul>
        {data.items.map(({ url, title, day, filer }) => (
          <Item key={url} url={url} title={title}>
            {day.replaceAll("-", ". ")}. · {filer}
          </Item>
        ))}
      </ul>
      <p className="muted">출처 {data.source}</p>
    </>
  );
}

/** 받은 차례와 글자를 그대로 보이고 사이에 다른 것을 넣지 않는다(네이버 약관) */
function NewsList({ code }: { code: string }) {
  const { data, error } = useQuery(feedQueries.news(code));
  if (!data) return <Waiting failed={error !== null} what="뉴스를" />;
  return (
    <>
      {data.items.length === 0 && <p className="muted">찾은 뉴스가 없습니다.</p>}
      <ul>
        {data.items.map(({ url, title, at }, i) => (
          <Item key={`${i}-${url}`} url={url} title={title}>
            {timeText(at)}
          </Item>
        ))}
      </ul>
      <p className="muted">
        출처 {data.source} · &ldquo;{data.query}&rdquo;로 찾아 다른 기사가 섞일 수 있습니다.
      </p>
    </>
  );
}

function Item({ url, title, children }: { url: string; title: string; children: ReactNode }) {
  return (
    <li>
      <a href={url} target="_blank" rel="noreferrer">
        {title}
      </a>{" "}
      <small>{children}</small>
    </li>
  );
}

function Waiting({ failed, what }: { failed: boolean; what: string }) {
  return failed ? (
    <p role="alert">{what} 받지 못했습니다. 잠시 뒤 다시 여세요.</p>
  ) : (
    <p>불러오는 중…</p>
  );
}
