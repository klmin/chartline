"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { notFound } from "next/navigation";
import { useState } from "react";

import { errorMessage, isNotFound } from "@/lib/api/error-message";
import {
  communityApi,
  communityQueries,
  type ReportedItem,
  type ReportReason,
} from "@/lib/api/community";
import { REASONS, writeError } from "@/lib/community";

import styles from "../../community/community.module.css";
import { Modal } from "../../modal";

/** 관리자가 아니면 없는 주소와 같은 화면을 보인다 */
export function ReportReview() {
  const client = useQueryClient();
  const { data, error } = useQuery(communityQueries.reports);
  const { data: bans } = useQuery({ ...communityQueries.bans, enabled: data !== undefined });
  const [problem, setProblem] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [banning, setBanning] = useState<ReportedItem>();
  if (isNotFound(error)) notFound();
  if (error) {
    return (
      <main>
        <p role="alert">{errorMessage(error, "신고를 불러오지 못했습니다")}</p>
      </main>
    );
  }
  if (!data) return <main />;
  const attempt = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setProblem(undefined);
    try {
      await work();
    } catch (failure) {
      setProblem(writeError(failure));
    } finally {
      await client.invalidateQueries({ queryKey: ["admin", "community"] });
      setBusy(false);
    }
  };
  const resolve = (item: ReportedItem, remove: boolean, ban = false) =>
    attempt(() => communityApi.resolve(item.target, item.id, { remove, ban }));
  return (
    <main className={styles.page}>
      <header>
        <h1>신고 처리</h1>
        <Link href="/admin">방문 통계</Link>
      </header>
      {problem && <p role="alert">{problem}</p>}
      {data.length === 0 && <p className="card">처리할 신고가 없습니다.</p>}
      {data.map((item) => (
        <section
          key={`${item.target}-${item.id}`}
          aria-label={`${item.target === "post" ? "글" : "댓글"}: ${item.title}`}
          className="card"
        >
          <h2>
            {item.target === "post" ? "글" : "댓글"}: {item.title}
          </h2>
          <p className={styles.meta}>
            <span>{item.nickname}</span>
            <span>{new Date(item.created_at).toLocaleString("ko-KR")}</span>
            <span>{item.hidden ? "가려짐" : "보이는 중"}</span>
            {item.banned && <span>쓰기 막음</span>}
          </p>
          <p className={styles.text}>{item.body}</p>
          <p className="muted">
            {Object.entries(item.reasons)
              .map(([reason, count]) => `${REASONS[reason as ReportReason]} ${count}건`)
              .join(", ") || "신고한 사람이 데이터를 지웠습니다"}
          </p>
          <div className="tools">
            <button type="button" disabled={busy} onClick={() => void resolve(item, false)}>
              문제없음
            </button>
            <button type="button" disabled={busy} onClick={() => void resolve(item, true)}>
              지우기
            </button>
            {!item.banned && (
              <button type="button" disabled={busy} onClick={() => setBanning(item)}>
                지우고 쓰기 막기
              </button>
            )}
            <Link href={{ pathname: "/community/post", query: { id: item.post_id } }}>글 보기</Link>
          </div>
        </section>
      ))}
      <section aria-label="쓰기를 막은 사람" className="card">
        <h2>쓰기를 막은 사람</h2>
        {bans?.length ? (
          <ul>
            {bans.map((ban) => (
              <li key={ban.user_id}>
                {ban.nickname || "데이터를 지우고 나간 사람"} (
                {new Date(ban.created_at).toLocaleDateString("ko-KR")}){" "}
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void attempt(() => communityApi.unban(ban.user_id))}
                >
                  풀기
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">없습니다.</p>
        )}
      </section>
      {banning && (
        <Modal
          title={`${banning.nickname} 님의 쓰기를 막을까요?`}
          onCancel={() => setBanning(undefined)}
        >
          <p>이 글이나 댓글을 지우고, 풀어 줄 때까지 글과 댓글을 쓰지 못하게 합니다.</p>
          <div className="tools">
            <button type="button" className="primary" onClick={() => setBanning(undefined)}>
              취소
            </button>
            <button
              type="button"
              onClick={() => {
                setBanning(undefined);
                void resolve(banning, true, true);
              }}
            >
              지우고 막기
            </button>
          </div>
        </Modal>
      )}
    </main>
  );
}
