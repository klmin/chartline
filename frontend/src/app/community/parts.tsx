import { useQuery, type UseInfiniteQueryResult } from "@tanstack/react-query";
import Link from "next/link";
import { notFound } from "next/navigation";
import { type ReactNode, useState } from "react";

import { loginUrl, meQuery } from "@/lib/api/account";
import {
  communityApi,
  communityQueries,
  type PostAuthor,
  type ReportReason,
  type Target,
} from "@/lib/api/community";
import { agoText, REASONS, splitLinks, writeError } from "@/lib/community";
import { tickerText } from "@/lib/symbol-name";

import { MarketIcon } from "../market-icon";
import { Modal } from "../modal";
import styles from "./community.module.css";

/** 커뮤니티를 켠 서버에서만 보인다. 꺼져 있으면 없는 주소와 같다 */
export function CommunityGate({ children }: { children: ReactNode }) {
  const { data, error } = useQuery(communityQueries.info);
  if (data && !data.enabled) notFound();
  if (error) return <p role="alert">커뮤니티를 불러오지 못했습니다. 잠시 뒤 다시 시도하세요.</p>;
  return data ? children : null;
}

/** 로그인한 사람. 모르는 동안은 undefined, 로그인하지 않았으면 null */
export function useUser() {
  return useQuery(meQuery).data?.user;
}

/**
 * 적는 사람. 적는 동안 로그인이 끝나도 그 사람으로 두어 적던 글을 지킨다(서버가 다시 확인한다).
 * 다른 사람으로 바뀌면 적던 글을 넘기지 않게 id 를 폼의 key 로 쓴다
 */
export function useWriter() {
  const user = useUser();
  const [writer, setWriter] = useState(user);
  if (user && user.id !== writer?.id) setWriter(user);
  return user ?? writer ?? user;
}

/** 글이 그사이 늘면 다음 쪽에 같은 것이 또 온다 */
export const withoutRepeats = <T extends { id: number }>(pages: { items: T[] }[] = []): T[] => [
  ...new Map(pages.flatMap(({ items }) => items).map((item) => [item.id, item])).values(),
];

export function More({
  label,
  query: { hasNextPage, isFetchingNextPage, isFetchNextPageError, fetchNextPage },
}: {
  label: string;
  query: Pick<
    UseInfiniteQueryResult,
    "hasNextPage" | "isFetchingNextPage" | "isFetchNextPageError" | "fetchNextPage"
  >;
}) {
  if (!hasNextPage) return null;
  return (
    <div className="tools">
      <button type="button" disabled={isFetchingNextPage} onClick={() => void fetchNextPage()}>
        {isFetchingNextPage ? "불러오는 중…" : label}
      </button>
      {isFetchNextPageError && (
        <span role="alert">더 불러오지 못했습니다. 잠시 뒤 다시 누르세요.</span>
      )}
    </div>
  );
}

export const useWritable = () => useQuery(communityQueries.info).data?.writable ?? false;

/** 쓸 수 없을 때 그 자리에 보일 것 */
export function LoginToWrite({ what }: { what: string }) {
  const user = useUser();
  const writable = useWritable();
  if (!writable) return <p className="muted">지금은 읽기만 할 수 있습니다.</p>;
  if (user !== null) return null;
  return (
    <p className="muted">
      {what} <a href={loginUrl()}>로그인</a>하세요.
    </p>
  );
}

/** 닉네임이 겹칠 수 있어 회원마다 정해진 두 색을 함께 보인다 */
export function AuthorName({ author }: { author: PostAuthor }) {
  return (
    <span className={styles.author}>
      <i
        aria-hidden="true"
        style={{ "--hue": author.hues[0], "--hue2": author.hues[1] } as React.CSSProperties}
      />
      {author.nickname}
    </span>
  );
}

export function Ago({ at }: { at: string }) {
  const [now] = useState(Date.now);
  return (
    <time dateTime={at} title={new Date(at).toLocaleString("ko-KR")}>
      {agoText(at, now)}
    </time>
  );
}

/** 글을 적는 중에는 화면을 떠나지 않게 linked 를 끈다 */
export function SymbolTag({ code, linked = true }: { code: string; linked?: boolean }) {
  const text = tickerText(code) ?? code;
  const label = (
    <>
      <MarketIcon code={code} name={text} />
      {text}
    </>
  );
  return linked ? (
    <Link href={{ pathname: "/chart", query: { code } }} className={styles.symbol}>
      {label}
    </Link>
  ) : (
    <span className={styles.symbol}>{label}</span>
  );
}

/** 글자만 보인다. HTML 로 읽지 않고 https:// 주소만 링크로 바꾼다 */
export function PlainText({ text }: { text: string }) {
  return (
    <p className={styles.text}>
      {splitLinks(text).map(({ text: part, href }, i) =>
        href ? (
          <a key={i} href={href} target="_blank" rel="nofollow ugc noopener noreferrer">
            {part}
          </a>
        ) : (
          part
        ),
      )}
    </p>
  );
}

/** 신고와 지우기. 지운 뒤에는 onRemoved 를 부른다 */
export function ItemActions({
  target,
  id,
  mine,
  canDelete,
  onRemoved,
}: {
  target: Target;
  id: number;
  mine: boolean;
  canDelete: boolean;
  onRemoved: () => void;
}) {
  const user = useUser();
  const [dialog, setDialog] = useState<"report" | "delete">();
  const [reason, setReason] = useState<ReportReason>("spam");
  const [message, setMessage] = useState<string>();
  const [busy, setBusy] = useState(false);
  const name = target === "post" ? "글" : "댓글";
  const close = () => setDialog(undefined);
  const attempt = async (work: () => Promise<void>) => {
    setBusy(true);
    setMessage(undefined);
    try {
      await work();
    } catch (error) {
      setMessage(writeError(error));
    } finally {
      setBusy(false);
      close();
    }
  };
  if (!user) return null;
  return (
    <span className={styles.actions}>
      {!mine && (
        <button type="button" onClick={() => setDialog("report")}>
          신고
        </button>
      )}
      {canDelete && (
        <button type="button" onClick={() => setDialog("delete")}>
          지우기
        </button>
      )}
      <span role="status">{message}</span>
      {dialog === "report" && (
        <Modal title={`이 ${name}을 신고할까요?`} onCancel={close}>
          <fieldset className={styles.reasons}>
            <legend className="muted">
              서로 다른 세 사람이 신고하면 운영자가 볼 때까지 가립니다.
            </legend>
            {(Object.keys(REASONS) as ReportReason[]).map((key) => (
              <label key={key}>
                <input
                  type="radio"
                  name="reason"
                  checked={reason === key}
                  onChange={() => setReason(key)}
                />{" "}
                {REASONS[key]}
              </label>
            ))}
          </fieldset>
          <div className="tools">
            <button
              type="button"
              className="primary"
              disabled={busy}
              onClick={() =>
                void attempt(async () => {
                  await communityApi.report(user.id, target, id, reason);
                  setMessage("신고했습니다.");
                })
              }
            >
              신고
            </button>
            <button type="button" onClick={close}>
              취소
            </button>
          </div>
        </Modal>
      )}
      {dialog === "delete" && (
        <Modal title={`이 ${name}을 지울까요?`} onCancel={close}>
          <p>되돌릴 수 없습니다.{target === "post" && " 달린 댓글은 남습니다."}</p>
          <div className="tools">
            <button type="button" className="primary" onClick={close}>
              취소
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void attempt(async () => {
                  await communityApi.remove(user.id, target, id);
                  onRemoved();
                })
              }
            >
              지우기
            </button>
          </div>
        </Modal>
      )}
    </span>
  );
}
