import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef, useState } from "react";

import type { User } from "@/lib/api/account";
import { type CommentItem, communityApi, communityQueries } from "@/lib/api/community";
import { COMMENT_MAX, lengthOf, writeError } from "@/lib/community";

import styles from "./community.module.css";
import {
  Ago,
  AuthorName,
  ItemActions,
  LoginToWrite,
  More,
  PlainText,
  useWritable,
  useWriter,
  withoutRepeats,
} from "./parts";

/** open 이 아니면(지운 글) 새 댓글을 받지 않는다 */
export function Comments({ id, postId, open }: { id: string; postId: number; open: boolean }) {
  const client = useQueryClient();
  const writer = useWriter();
  const writable = useWritable();
  const heading = useRef<HTMLHeadingElement>(null);
  const query = useInfiniteQuery(communityQueries.comments(id));
  const { data, error } = query;
  const comments = withoutRepeats(data?.pages);
  // 글의 키가 댓글 키의 앞부분이라 댓글 수와 댓글을 함께 다시 받는다
  const refresh = () => client.invalidateQueries({ queryKey: communityQueries.post(id).queryKey });
  const actions = (comment: CommentItem) => (
    <ItemActions
      target="comment"
      id={comment.id}
      mine={comment.mine}
      canDelete={comment.can_delete}
      onRemoved={() => {
        heading.current?.focus(); // 누른 단추가 사라진다
        void refresh();
      }}
    />
  );
  return (
    <section aria-label="댓글" className="card">
      <h2 ref={heading} tabIndex={-1}>
        댓글
      </h2>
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
                    {actions(comment)}
                  </div>
                  <PlainText text={comment.body} />
                </>
              ) : (
                <div className={styles.meta}>
                  <span>신고로 가린 댓글입니다.</span>
                  {comment.can_delete && actions(comment)}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      <More label="댓글 더 보기" query={query} />
      {open &&
        (writer && writable ? (
          <CommentForm key={writer.id} writer={writer} postId={postId} onWritten={refresh} />
        ) : (
          <LoginToWrite what="댓글을 쓰려면" />
        ))}
    </section>
  );
}

function CommentForm({
  writer,
  postId,
  onWritten,
}: {
  writer: User;
  postId: number;
  onWritten: () => Promise<void>;
}) {
  const [text, setText] = useState("");
  const [problem, setProblem] = useState<string>();
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const length = lengthOf(text);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setProblem(undefined);
    setDone(false);
    try {
      await communityApi.comment(writer.id, postId, text);
      setText("");
      setDone(true); // 댓글이 많으면 쓴 것이 뒤쪽에 있어 바로 보이지 않는다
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
        placeholder={`${writer.nickname} 이름으로 누구에게나 보입니다`}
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
        <span role="status">{done && "댓글을 올렸습니다."}</span>
        {problem && <span role="alert">{problem}</span>}
      </div>
    </form>
  );
}
