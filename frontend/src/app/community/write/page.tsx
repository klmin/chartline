import type { Metadata } from "next";
import { Suspense } from "react";

import styles from "../community.module.css";
import { PostForm } from "../post-form";

export const metadata: Metadata = { title: "글쓰기", robots: { index: false } };

export default function WritePage() {
  return (
    <main className={styles.page}>
      <h1>글쓰기</h1>
      <Suspense>
        <PostForm />
      </Suspense>
    </main>
  );
}
