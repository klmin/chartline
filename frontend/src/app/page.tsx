import { pageMetadata, SITE_NAME, SITE_URL } from "@/lib/site";

import { EarningsSchedule } from "./earnings-schedule";
import { FedRates } from "./fed-rates";
import { Holdings } from "./holdings";
import { MarketOverview } from "./market-overview";
import { MarketSentiment } from "./market-sentiment";
import { PerAccount } from "./per-account";
import { RecentFilings } from "./recent-filings";
import { Sales } from "./sales";
import { Watchlist } from "./watchlist";

export const metadata = pageMetadata("/");

// 검색 결과에 주소 대신 사이트 이름이 나오게 한다
const WEBSITE = JSON.stringify({
  "@context": "https://schema.org",
  "@type": "WebSite",
  name: SITE_NAME,
  url: `${SITE_URL}/`,
});

export default function Home() {
  return (
    <main className="home">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: WEBSITE }} />
      <h1 className="visually-hidden">시황</h1>
      <PerAccount>
        <Watchlist />
        <EarningsSchedule />
        <RecentFilings />
        <Holdings />
        <Sales />
      </PerAccount>
      <MarketOverview />
      <div className="aside">
        <MarketSentiment />
        <FedRates />
      </div>
    </main>
  );
}
