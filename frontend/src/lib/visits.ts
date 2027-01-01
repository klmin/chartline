import { apiBaseUrl } from "@/lib/config";

/** 유입이 없거나 브라우저가 알려 주지 않을 때. 즐겨찾기, 앱 안의 링크, 주소 입력이 섞여 있다 */
export const DIRECT = "direct";

const SOURCE = /^[a-z0-9._-]{1,100}$/; // 서버(backend/app/visit/router.py)와 같아야 한다

type Entry = { search: string; referrer: string; host: string; reloaded: boolean };

/** 어디서 들어왔는지. 호스트나 utm_source 만 남기고 전체 주소와 검색어는 버린다. 사이트 안에서 왔으면 undefined */
export function sourceOf({ search, referrer, host, reloaded }: Entry): string | undefined {
  if (reloaded) return undefined;
  const utm = new URLSearchParams(search).get("utm_source")?.trim().toLowerCase() ?? "";
  if (SOURCE.test(utm)) return utm;
  if (!URL.canParse(referrer)) return DIRECT;
  const from = new URL(referrer);
  if (from.host === host) return undefined;
  const name = from.hostname.replace(/^www\./, "");
  return SOURCE.test(name) ? name : DIRECT;
}

let entered = false;

/** 처음 연 화면에서만 유입을 본다. 그 뒤에는 화면을 옮겨도 document.referrer 가 그대로다 */
function entrySource(): string | undefined {
  if (entered) return undefined;
  entered = true;
  const [navigation] = performance.getEntriesByType("navigation");
  return sourceOf({
    search: location.search,
    referrer: document.referrer,
    host: location.host,
    reloaded: (navigation as PerformanceNavigationTiming | undefined)?.type === "reload",
  });
}

/** 공개 서버만 HTTPS 다. PC 앱과 로컬에서는 보내지 않는다 */
const isPublicSite = () => location.protocol === "https:";

/** 화면을 열었다고 서버에 알린다(ADR 0045). 실패해도 화면은 그대로다 */
export function sendVisit(path: string, symbol: string | null): void {
  const source = entrySource();
  if (!isPublicSite() || navigator.webdriver) return;
  void fetch(`${apiBaseUrl()}/api/visits`, {
    method: "POST",
    keepalive: true, // 바로 다른 화면으로 떠나도 보낸다
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path, symbol: symbol ?? undefined, source }),
  }).catch(() => {});
}
