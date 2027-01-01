"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { notFound, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { isNotFound } from "@/lib/api/error-message";
import { communityApi, communityQueries, type PostDetail } from "@/lib/api/community";
import { writeError } from "@/lib/community";

import { Comments } from "./comments";
import styles from "./community.module.css";
import {
  Ago,
  AuthorName,
  CommunityGate,
  ItemActions,
  PlainText,
  SymbolTag,
  useUser,
  useWritable,
} from "./parts";

export function PostView() {
  const id = useSearchParams().get("id") ?? "";
  if (!/^[1-9]\d{0,17}$/.test(id)) notFound();
  return (
    <CommunityGate>
      <Post key={id} id={id} />
    </CommunityGate>
  );
}

function Post({ id }: { id: string }) {
  const client = useQueryClient();
  const router = useRouter();
  const { data, error } = useQuery(communityQueries.post(id));
  const title = data?.post?.title;
  const shown = title !== undefined;
  useEffect(() => {
    if (shown) void communityApi.view(Number(id)).catch(() => {}); // 세지 못해도 글은 보인다
  }, [id, shown]);
  useEffect(() => {
    if (title) document.title = `${title} | 커뮤니티`;
  }, [title]);
  if (isNotFound(error)) notFound();
  if (!data) {
    return error ? (
      <p role="alert">글을 불러오지 못했습니다. 잠시 뒤 다시 시도하세요.</p>
    ) : (
      <p>불러오는 중…</p>
    );
  }
  const removed = () => {
    void client.invalidateQueries({ queryKey: ["community", "posts"] });
    router.push("/community");
  };
  const { post } = data;
  return (
    <>
      <p>
        <Link href="/community">← 커뮤니티</Link>
      </p>
      <article className={`card ${styles.article}`}>
        {post ? (
          <>
            {post.symbol && <SymbolTag code={post.symbol} />}
            <h1>{post.title}</h1>
            <p className={styles.meta}>
              <AuthorName author={post.author} />
              <Ago at={post.created_at} />
              <span>조회 {post.views.toLocaleString()}</span>
            </p>
            <PlainText text={data.body} />
            <p className="muted">투자 판단과 책임은 본인에게 있습니다.</p>
            <div className={styles.foot}>
              <Votes id={id} data={data} />
              <ItemActions
                target="post"
                id={data.id}
                mine={data.mine}
                canDelete={data.can_delete}
                onRemoved={removed}
              />
            </div>
          </>
        ) : (
          <>
            <h1>{data.state === "deleted" ? "지운 글입니다" : "신고로 가린 글입니다"}</h1>
            {data.state === "hidden" && <p>운영자가 확인한 뒤 되돌리거나 지웁니다.</p>}
            {data.can_delete && (
              <ItemActions
                target="post"
                id={data.id}
                mine={data.mine}
                canDelete
                onRemoved={removed}
              />
            )}
          </>
        )}
      </article>
      {data.state !== "hidden" && (
        <Comments id={id} postId={data.id} open={data.state === "visible"} />
      )}
    </>
  );
}

const VOTES = [
  { value: 1, label: "좋아요", count: "likes" },
  { value: -1, label: "싫어요", count: "dislikes" },
] as const;

/** 다시 누르면 취소한다. 서버가 답한 뒤에 바꾼다 */
function Votes({ id, data }: { id: string; data: PostDetail }) {
  const client = useQueryClient();
  const user = useUser();
  const writable = useWritable();
  const [message, setMessage] = useState<string>();
  const [busy, setBusy] = useState(false);
  const vote = async (value: number) => {
    setBusy(true);
    setMessage(undefined);
    try {
      const { my_vote, ...counts } = await communityApi.vote(
        data.id,
        value === data.my_vote ? 0 : value,
      );
      client.setQueryData<PostDetail>(
        communityQueries.post(id).queryKey,
        (old) => old && { ...old, my_vote, post: old.post && { ...old.post, ...counts } },
      );
    } catch (error) {
      setMessage(writeError(error));
    } finally {
      setBusy(false);
    }
  };
  const blocked = !user
    ? "로그인하면 누를 수 있습니다"
    : data.mine
      ? "자기 글에는 누를 수 없습니다"
      : undefined;
  return (
    <div className={styles.votes}>
      {VOTES.map(({ value, label, count }) => (
        <button
          key={value}
          type="button"
          aria-pressed={data.my_vote === value}
          disabled={busy || !writable || blocked !== undefined}
          title={blocked}
          onClick={() => void vote(value)}
        >
          {label} {data.post?.[count].toLocaleString()}
        </button>
      ))}
      <span role="status">{message}</span>
    </div>
  );
}
