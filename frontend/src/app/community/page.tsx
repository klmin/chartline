import type { Metadata } from "next";
import { Suspense } from "react";

import styles from "./community.module.css";
import { PostList } from "./post-list";

// 처음에는 검색에 내보내지 않는다. 광고 글이 사이트의 검색 결과를 망치지 않게(ADR 0049)
export const metadata: Metadata = { title: "커뮤니티", robots: { index: false } };

export default function CommunityPage() {
  return (
    <main className={styles.page}>
      <Suspense>
        <PostList />
      </Suspense>
    </main>
  );
}
