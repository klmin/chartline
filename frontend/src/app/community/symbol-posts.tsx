import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { communityQueries } from "@/lib/api/community";

import styles from "./community.module.css";
import { Ago } from "./parts";

const SHOWN = 5;

/** 차트 옆에 그 종목의 최근 글. 글이 없으면 자리를 차지하지 않는다(ADR 0049) */
export function SymbolPosts({ code }: { code: string }) {
  const { data: info } = useQuery(communityQueries.info);
  const { data } = useInfiniteQuery({
    ...communityQueries.posts("latest", code),
    enabled: info?.enabled ?? false,
  });
  const posts = data?.pages[0]?.items.slice(0, SHOWN) ?? [];
  if (posts.length === 0) return null;
  return (
    <section aria-label="이 종목의 글" className="card">
      <h2>이 종목의 글</h2>
      <ul className={styles.brief}>
        {posts.map((post) => (
          <li key={post.id}>
            <Link href={{ pathname: "/community/post", query: { id: post.id } }}>{post.title}</Link>{" "}
            <small>
              <Ago at={post.created_at} />
            </small>
          </li>
        ))}
      </ul>
      <p>
        <Link href={{ pathname: "/community", query: { code } }}>모두 보기</Link>
      </p>
    </section>
  );
}
