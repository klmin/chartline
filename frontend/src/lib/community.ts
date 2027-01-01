import { ApiError } from "@/lib/api/client";
import type { Refusal, ReportReason } from "@/lib/api/community";

/** 서버(backend/app/community/rules.py)와 같아야 한다 */
export const TITLE_MAX = 100;
export const BODY_MAX = 5000;
export const COMMENT_MAX = 1000;

/** 서버는 글자를 코드 포인트로 센다. length 로 세면 그림 글자가 둘이 된다 */
export const lengthOf = (text: string) => [...text.trim()].length;

const REFUSALS: Record<Refusal, string> = {
  read_only: "지금은 읽기만 할 수 있습니다.",
  too_new: "처음 로그인하고 10분이 지나야 쓸 수 있습니다.",
  banned: "운영자가 글쓰기를 막은 계정입니다. 문의는 help@klmin.dev 로 보내 주세요.",
  too_fast: "너무 자주 썼습니다. 잠시 뒤 다시 시도하세요.",
  own: "자기 글과 댓글에는 할 수 없습니다.",
  not_yours: "다른 사람이 쓴 것은 지울 수 없습니다.",
};

/** 쓰지 못한 까닭 */
export function writeError(error: unknown): string {
  if (!(error instanceof ApiError)) return "하지 못했습니다. 잠시 뒤 다시 시도하세요.";
  const reason = REFUSALS[error.detail as Refusal];
  if (reason) return reason;
  if (error.status === 401)
    return "로그인이 끝났거나 바뀌었습니다. 새 탭에서 로그인한 뒤 다시 누르세요.";
  if (error.status === 404) return "지워졌거나 가려진 글입니다.";
  if (error.status === 422) return "쓸 수 없는 글자가 있거나 너무 깁니다.";
  if (error.status === 429) return REFUSALS.too_fast;
  if (error.status === 0) return `${error.message}. 잠시 뒤 다시 시도하세요.`;
  return "하지 못했습니다. 잠시 뒤 다시 시도하세요.";
}

export const REASONS: Record<ReportReason, string> = {
  spam: "광고나 도배",
  abuse: "욕설, 비방, 차별",
  manipulation: "매수 권유, 수익 보장, 시세 조종",
  privacy: "개인정보 노출",
  other: "그 밖의 것",
};

// 주소에 바로 붙여 쓴 한글("a.com입니다")이 다른 주소로 이어지지 않게 아스키만 받는다
const LINK = /https:\/\/[a-z\d.-]+(:\d+)?([/?#][\w!#$%&()*+,./:;=?@[\]^`{|}~-]*)?/gi;

const count = (text: string, char: string) => text.split(char).length - 1;

export type TextPart = { text: string; href?: string };

/** https:// 만 링크로 나눈다. 문장 끝의 문장 부호와 짝이 없는 닫는 괄호는 주소에 넣지 않는다 */
export function splitLinks(text: string): TextPart[] {
  const parts: TextPart[] = [];
  let end = 0;
  for (const match of text.matchAll(LINK)) {
    let href = match[0];
    while (/[.,!?:;]$/.test(href) || (href.endsWith(")") && count(href, ")") > count(href, "(")))
      href = href.slice(0, -1);
    if (!URL.canParse(href)) continue;
    if (match.index > end) parts.push({ text: text.slice(end, match.index) });
    parts.push({ text: href, href });
    end = match.index + href.length;
  }
  if (end < text.length) parts.push({ text: text.slice(end) });
  return parts;
}

const DAY = 86_400_000;
const date = new Intl.DateTimeFormat("ko-KR", {
  year: "numeric",
  month: "numeric",
  day: "numeric",
});

/** 방금, 5분 전, 3시간 전, 2일 전. 일주일이 지나면 날짜 */
export function agoText(at: string, now: number): string {
  const ms = now - Date.parse(at);
  if (ms < 60_000) return "방금";
  if (ms < 3_600_000) return `${Math.floor(ms / 60_000)}분 전`;
  if (ms < DAY) return `${Math.floor(ms / 3_600_000)}시간 전`;
  if (ms < 7 * DAY) return `${Math.floor(ms / DAY)}일 전`;
  return date.format(Date.parse(at));
}
