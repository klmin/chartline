import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { communityApi, communityQueries } from "@/lib/api/community";
import { COMMENT_MAX, lengthOf, writeError } from "@/lib/community";

import styles from "./community.module.css";
import {
  Ago,
  AuthorName,
  ItemActions,
  LoginToWrite,
  PlainText,
  useUser,
  useWritable,
} from "./parts";

/** open 이 아니면(지운 글) 새 댓글을 받지 않는다 */
export function Comments({ id, postId, open }: { id: string; postId: number; open: boolean }) {
  const client = useQueryClient();
  const { data, error, hasNextPage, isFetchingNextPage, fetchNextPage } = useInfiniteQuery(
    communityQueries.comments(id),
  );
  const comments = data?.pages.flatMap((page) => page.items) ?? [];
  // 글의 키가 댓글 키의 앞부분이라 댓글 수와 댓글을 함께 다시 받는다
  const refresh = () => client.invalidateQueries({ queryKey: communityQueries.post(id).queryKey });
  return (
    <section aria-label="댓글" className="card">
      <h2>댓글</h2>
      {error && !data ? (
        <p role="alert">댓글을 불러오지 못했습니다. 잠시 뒤 다시 시도하세요.</p>
      ) : !data ? (
        <p>불러오는 중…</p>
      ) : comments.length === 0 ? (
        <p className="muted">아직 댓글이 없습니다.</p>
      ) : (
        <ul className={styles.comments}>
          {comments.map((comment) => (
            <li key={comment.id}>
              {comment.author && comment.body !== null ? (
                <>
                  <div className={styles.meta}>
                    <AuthorName author={comment.author} />
                    <Ago at={comment.created_at} />
                    <ItemActions
                      target="comment"
                      id={comment.id}
                      mine={comment.mine}
                      canDelete={comment.can_delete}
                      onRemoved={() => void refresh()}
                    />
                  </div>
                  <PlainText text={comment.body} />
                </>
              ) : (
                <p className="muted">신고로 가린 댓글입니다.</p>
              )}
            </li>
          ))}
        </ul>
      )}
      {hasNextPage && (
        <button type="button" disabled={isFetchingNextPage} onClick={() => void fetchNextPage()}>
          {isFetchingNextPage ? "불러오는 중…" : "댓글 더 보기"}
        </button>
      )}
      {open && <CommentForm postId={postId} onWritten={refresh} />}
    </section>
  );
}

function CommentForm({ postId, onWritten }: { postId: number; onWritten: () => Promise<void> }) {
  const user = useUser();
  const writable = useWritable();
  const [text, setText] = useState("");
  const [problem, setProblem] = useState<string>();
  const [busy, setBusy] = useState(false);
  if (!user || !writable) return <LoginToWrite what="댓글을 쓰려면" />;
  const length = lengthOf(text);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setProblem(undefined);
    try {
      await communityApi.comment(user.id, postId, text);
      setText("");
      await onWritten();
    } catch (error) {
      setProblem(writeError(error));
    } finally {
      setBusy(false);
    }
  };
  return (
    <form className={styles.form} onSubmit={(event) => void submit(event)}>
      <textarea
        aria-label="댓글"
        placeholder={`${user.nickname} 이름으로 누구에게나 보입니다`}
        rows={3}
        value={text}
        onChange={({ currentTarget }) => setText(currentTarget.value)}
      />
      <div className="tools">
        <button
          type="submit"
          className="primary"
          disabled={busy || length === 0 || length > COMMENT_MAX}
        >
          댓글 쓰기
        </button>
        <span className="muted">
          {length.toLocaleString()}/{COMMENT_MAX.toLocaleString()}자
        </span>
        {problem && <span role="alert">{problem}</span>}
      </div>
    </form>
  );
}
