import type { Metadata } from "next";
import { Suspense } from "react";

import styles from "../community.module.css";
import { PostView } from "../post-view";

export const metadata: Metadata = { title: "커뮤니티", robots: { index: false } };

export default function PostPage() {
  return (
    <main className={styles.page}>
      <Suspense>
        <PostView />
      </Suspense>
    </main>
  );
}
