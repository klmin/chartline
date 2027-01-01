"use client";

import { useInfiniteQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { communityQueries, type PostSummary, type Sort } from "@/lib/api/community";
import { tickerText } from "@/lib/symbol-name";

import styles from "./community.module.css";
import {
  Ago,
  AuthorName,
  CommunityGate,
  LoginToWrite,
  SymbolTag,
  useUser,
  useWritable,
} from "./parts";

const SORTS: { key: Sort; label: string }[] = [
  { key: "latest", label: "최신" },
  { key: "likes", label: "좋아요" },
  { key: "views", label: "조회수" },
];

/** 정렬과 종목은 주소에 두어 글을 보고 돌아와도 그대로다 */
export function PostList() {
  return (
    <CommunityGate>
      <Posts />
    </CommunityGate>
  );
}

function Posts() {
  const params = useSearchParams();
  const code = params.get("code")?.toUpperCase() || undefined;
  const sort = SORTS.find(({ key }) => key === params.get("sort"))?.key ?? "latest";
  const user = useUser();
  const writable = useWritable();
  const { data, error, hasNextPage, isFetchingNextPage, fetchNextPage } = useInfiniteQuery(
    communityQueries.posts(sort, code),
  );
  const posts = data?.pages.flatMap((page) => page.items) ?? [];
  return (
    <>
      <header>
        <h1>커뮤니티</h1>
        {code && (
          <p>
            <b>{tickerText(code) ?? code}</b> 글만 보는 중 <Link href="/community">전체 보기</Link>
          </p>
        )}
        <div className="tools">
          <nav aria-label="정렬" className={styles.sorts}>
            {SORTS.map(({ key, label }) => (
              <Link
                key={key}
                href={{ pathname: "/community", query: { ...(code && { code }), sort: key } }}
                replace
                aria-current={key === sort ? "true" : undefined}
              >
                {label}
              </Link>
            ))}
          </nav>
          {user && writable && (
            <Link
              href={{ pathname: "/community/write", query: code ? { code } : {} }}
              className="button"
            >
              글쓰기
            </Link>
          )}
        </div>
      </header>
      <LoginToWrite what="글을 쓰려면" />
      {error && !data ? (
        <p role="alert">글을 불러오지 못했습니다. 잠시 뒤 다시 시도하세요.</p>
      ) : !data ? (
        <p>불러오는 중…</p>
      ) : posts.length === 0 ? (
        <p className="card">
          {sort === "latest" ? "아직 글이 없습니다." : "최근 7일 동안 올라온 글이 없습니다."}
        </p>
      ) : (
        <ul className={`card ${styles.posts}`}>
          {posts.map((post) => (
            <li key={post.id}>
              <PostRow post={post} />
            </li>
          ))}
        </ul>
      )}
      {hasNextPage && (
        <button type="button" disabled={isFetchingNextPage} onClick={() => void fetchNextPage()}>
          {isFetchingNextPage ? "불러오는 중…" : "더 보기"}
        </button>
      )}
      <p className="muted">
        {sort !== "latest" && "최근 7일의 글을 견줍니다. "}글은 회원의 의견이며 chartline 의 의견이
        아닙니다. 투자 판단과 책임은 본인에게 있습니다.
      </p>
    </>
  );
}

function PostRow({ post }: { post: PostSummary }) {
  return (
    <>
      <div className={styles.title}>
        {post.symbol && <SymbolTag code={post.symbol} />}
        <Link href={{ pathname: "/community/post", query: { id: post.id } }}>{post.title}</Link>
        {post.comments > 0 && (
          <span className={styles.count} aria-label={`댓글 ${post.comments}개`}>
            {post.comments}
          </span>
        )}
      </div>
      <p className={styles.meta}>
        <AuthorName author={post.author} />
        <Ago at={post.created_at} />
        <span>조회 {post.views.toLocaleString()}</span>
        <span>좋아요 {post.likes.toLocaleString()}</span>
      </p>
    </>
  );
}
