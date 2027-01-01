"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, useState } from "react";

import type { User } from "@/lib/api/account";
import { communityApi } from "@/lib/api/community";
import { BODY_MAX, lengthOf, TITLE_MAX, writeError } from "@/lib/community";

import { SymbolSearch } from "../symbol-search";
import styles from "./community.module.css";
import { CommunityGate, LoginToWrite, SymbolTag, useWritable, useWriter } from "./parts";

const withSymbol = (code: string) => ({ pathname: "/community/write", query: { code } });

export function PostForm() {
  return (
    <CommunityGate>
      <Writer />
    </CommunityGate>
  );
}

function Writer() {
  const writer = useWriter();
  const writable = useWritable();
  if (!writer || !writable) return <LoginToWrite what="글을 쓰려면" />;
  return <Form key={writer.id} writer={writer} />;
}

function Form({ writer }: { writer: User }) {
  const client = useQueryClient();
  const router = useRouter();
  const code = useSearchParams().get("code")?.toUpperCase() || null; // 붙일 종목. 고르면 주소만 바뀌어 적던 글이 남는다
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [problem, setProblem] = useState<string>();
  const [busy, setBusy] = useState(false);
  const lengths = { title: lengthOf(title), body: lengthOf(body) };
  const ready =
    lengths.title > 0 && lengths.title <= TITLE_MAX && lengths.body > 0 && lengths.body <= BODY_MAX;
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setProblem(undefined);
    try {
      const { id } = await communityApi.write(writer.id, { title, body, symbol: code });
      void client.invalidateQueries({ queryKey: ["community", "posts"] });
      router.replace(`/community/post?id=${id}`);
    } catch (error) {
      setProblem(writeError(error));
      setBusy(false);
    }
  };
  return (
    <>
      <p>
        <b>{writer.nickname}</b> 이름으로 누구에게나 보입니다. 전화번호나 계좌처럼 알려지면 안 되는
        것은 적지 마세요.
      </p>
      <div className={`card ${styles.attach}`}>
        {code ? (
          <p>
            붙인 종목 <SymbolTag code={code} linked={false} />{" "}
            <Link href="/community/write" replace>
              떼기
            </Link>
          </p>
        ) : (
          <>
            <p className="muted">
              종목을 붙이면 그 종목의 차트 화면에도 보입니다(고르지 않아도 됩니다).
            </p>
            <SymbolSearch hrefOf={withSymbol} autoFocus={false} />
          </>
        )}
      </div>
      <form className={`card ${styles.form}`} onSubmit={(event) => void submit(event)}>
        <label>
          제목
          <input value={title} onChange={({ currentTarget }) => setTitle(currentTarget.value)} />
        </label>
        {lengths.title > TITLE_MAX && (
          <p role="alert">
            제목은 {TITLE_MAX}자까지입니다(지금 {lengths.title}자).
          </p>
        )}
        <label>
          내용
          <textarea
            rows={12}
            value={body}
            onChange={({ currentTarget }) => setBody(currentTarget.value)}
          />
        </label>
        <div className="tools">
          <button type="submit" className="primary" disabled={busy || !ready}>
            {busy ? "올리는 중…" : "올리기"}
          </button>
          <span className="muted">
            {lengths.body.toLocaleString()}/{BODY_MAX.toLocaleString()}자
          </span>
          {problem && <span role="alert">{problem}</span>}
        </div>
      </form>
      <section className="card">
        <h2>지켜 주세요</h2>
        <ul>
          <li>매수·매도 권유, 수익 보장, 리딩방 홍보, 거짓 소문은 지웁니다.</li>
          <li>욕설, 비방, 광고, 다른 사람의 개인정보는 지웁니다.</li>
          <li>올린 글은 고칠 수 없습니다. 지우고 다시 쓸 수 있습니다.</li>
        </ul>
      </section>
    </>
  );
}
