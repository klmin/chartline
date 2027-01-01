"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { createSyncedValues } from "@/lib/account-copy";
import { accountStatus } from "@/lib/account-status";
import {
  accountApi,
  deleteMyData,
  loginUrl,
  logout,
  type Me,
  meQuery,
  type User,
} from "@/lib/api/account";
import { ApiError } from "@/lib/api/client";
import { exportBackup } from "@/lib/backup-store";
import { useAccountStatus } from "@/lib/hooks/use-account-status";
import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { copyOwner } from "@/lib/owned-value";
import { keepPush, stopPush } from "@/lib/push";
import { createSync } from "@/lib/sync";

import { Modal } from "./modal";

const RETRY_MS = 30_000;

/** 로그인을 쓰지 않는 서버(PC 앱, 개발 서버)이거나 아직 모르면 undefined */
function useMe(): Me | undefined {
  const { data, isPending } = useQuery({
    ...meQuery,
    // 서버가 돌아오면 이어서 저장한다
    refetchInterval: ({ state }) => (state.error ? RETRY_MS : false),
  });
  const alone = !isPending && !(data?.login_enabled && data.user);
  useEffect(() => {
    if (alone) accountStatus.set({ syncing: false });
  }, [alone]);
  return data?.login_enabled ? data : undefined;
}

/** 로그인 단추나 로그인한 사람의 메뉴 */
export function Account() {
  const me = useMe();
  useEffect(() => {
    const url = new URL(window.location.href);
    if (url.searchParams.get("login") !== "failed") return;
    url.searchParams.delete("login");
    window.history.replaceState(window.history.state, "", url);
    accountStatus.tell("로그인하지 못했습니다. 잠시 뒤 다시 시도하세요.");
  }, []);
  if (!me) return null;
  return (
    <div className="account">
      {me.user ? (
        <SignedIn key={me.user.id} user={me.user} />
      ) : (
        <a href={loginUrl()} className="button" aria-label="klmin.dev 계정으로 로그인">
          로그인
        </a>
      )}
    </div>
  );
}

function SignedIn({ user }: { user: User }) {
  const client = useQueryClient();
  const { asking, stuck } = useAccountStatus();
  const [dialog, setDialog] = useState<"logout" | "delete">();
  /** 하는 동안 적은 것은 갈 곳이 없어 화면을 막는다 */
  const [busy, setBusy] = useState<string>();
  const [problem, setProblem] = useState<string>();
  const menu = useRef<HTMLDetailsElement>(null);
  const [sync] = useState(() =>
    createSync({
      userId: user.id,
      values: createSyncedValues(),
      api: accountApi,
      whoami: async () => (await client.fetchQuery({ ...meQuery, staleTime: 0 })).user?.id ?? null,
      status: accountStatus,
    }),
  );
  useEffect(() => sync.start(), [sync]);
  useEffect(() => void keepPush(user.id), [user.id]);
  useEffect(() => {
    const closeOutside = ({ target }: PointerEvent) => {
      if (menu.current && !menu.current.contains(target as Node)) menu.current.open = false;
    };
    document.addEventListener("pointerdown", closeOutside);
    return () => document.removeEventListener("pointerdown", closeOutside);
  }, []);

  /** 누른 단추가 메뉴와 함께 사라진다. 창을 닫으면 초점이 이리로 돌아온다 */
  const closeMenu = () => {
    if (!menu.current?.open) return;
    menu.current.open = false;
    menu.current.querySelector("summary")?.focus();
  };
  const attempt = async (doing: string, failure: string, work: () => Promise<void>) => {
    closeMenu();
    setBusy(doing);
    setProblem(undefined);
    try {
      await work();
    } catch (error) {
      const ended = error instanceof ApiError && error.status === 401;
      if (ended) void client.invalidateQueries({ queryKey: meQuery.queryKey });
      const text = ended
        ? "로그인이 이미 끝나 있습니다. 다시 로그인해 확인하세요."
        : `${failure} 잠시 뒤 다시 시도하세요.`;
      if (asking) setProblem(text);
      else accountStatus.tell(text);
    } finally {
      setBusy(undefined);
    }
  };
  const signedOut = () =>
    client.setQueryData<Me>(meQuery.queryKey, { login_enabled: true, user: null });

  /** keep 이 아니면 저장하지 못한 것도 지운다 */
  const leave = (keep: boolean) =>
    attempt("로그아웃하는 중입니다", "로그아웃하지 못했습니다.", async () => {
      await stopPush().catch(() => {}); // 못 끄면 로그아웃한 화면에 끄는 단추가 남는다
      const { redirect_to } = await sync.leave(logout, keep);
      signedOut();
      window.location.assign(redirect_to);
    });
  /** 남은 것을 보내 본 뒤, 사람이 볼 것이 있으면 로그아웃하지 않고 먼저 보인다 */
  const logOut = () =>
    attempt("로그아웃하는 중입니다", "로그아웃하지 못했습니다.", async () => {
      const { notices } = accountStatus.current();
      const sent = await sync.flush();
      if (accountStatus.current().notices !== notices)
        accountStatus.tell("확인할 것이 생겨 로그아웃하지 않았습니다. 읽고 다시 로그아웃하세요.");
      else if (sent) await leave(true);
      else setDialog("logout");
    });
  const erase = () =>
    attempt("지우는 중입니다", "지우지 못했습니다.", async () => {
      await stopPush().catch(() => {}); // 못 끄면 로그아웃한 화면에 끄는 단추가 남는다
      await sync.leave(() => deleteMyData(user.id), false);
      signedOut();
      accountStatus.tell("chartline 에 둔 데이터를 모두 지우고 로그아웃했습니다.");
    });
  const cancel = () => setDialog(undefined);

  return (
    <>
      <details
        ref={menu}
        onKeyDown={({ key }) => {
          if (key === "Escape") closeMenu();
        }}
      >
        <summary aria-label={`${user.nickname} 계정 메뉴`}>
          <span>{user.nickname}</span>
        </summary>
        <div className="card">
          <button type="button" onClick={() => void logOut()}>
            로그아웃
          </button>
          <button
            type="button"
            onClick={() => {
              closeMenu();
              setDialog("delete");
            }}
          >
            내 데이터 지우기
          </button>
          <Link href="/privacy" onClick={closeMenu}>
            개인정보 처리방침
          </Link>
        </div>
      </details>
      {asking && (
        <Modal title="이 브라우저에 적어 둔 것을 계정에 합칠까요?">
          <p>
            로그인하기 전에 이 브라우저에 적은 관심종목, 내 가격, 보유 종목, 메모, 판 기록이
            있습니다.
          </p>
          <ul>
            <li>
              <b>합치기</b>: 계정에 없는 것을 더합니다. 계정에 이미 있는 종목은 계정의 것을 남기고,
              자리가 모자라면 넣지 못합니다.
            </li>
            <li>
              <b>계정의 것만 쓰기</b>: 이 브라우저에 적어 둔 것은 지워지고 되돌릴 수 없습니다.
            </li>
          </ul>
          {(problem ?? stuck) && <p role="alert">{problem ?? stuck}</p>}
          <div className="tools">
            <button type="button" className="primary" onClick={() => sync.answer(true)}>
              합치기
            </button>
            <button type="button" onClick={() => sync.answer(false)}>
              지우고 계정의 것만 쓰기
            </button>
            <button type="button" onClick={exportBackup}>
              먼저 파일로 내보내기
            </button>
            <button type="button" onClick={() => void leave(true)}>
              취소하고 로그아웃
            </button>
          </div>
        </Modal>
      )}
      {dialog === "logout" && (
        <Modal title="저장하지 못한 것이 있습니다" onCancel={cancel}>
          <p>
            아직 계정에 저장하지 못한 것이 있습니다. 로그아웃하면 이 브라우저에서 지워져 되살릴 수
            없습니다.
          </p>
          <div className="tools">
            <button type="button" className="primary" onClick={cancel}>
              취소
            </button>
            <button type="button" onClick={exportBackup}>
              파일로 내보내기
            </button>
            <button
              type="button"
              onClick={() => {
                cancel();
                void leave(false);
              }}
            >
              그래도 로그아웃
            </button>
          </div>
        </Modal>
      )}
      {dialog === "delete" && (
        <Modal title="내 데이터를 지울까요?" onCancel={cancel}>
          <p>
            관심종목, 내 가격, 보유 종목, 메모, 판 기록과 로그인 기록을 chartline 서버와 이
            브라우저에서 지우고 로그아웃합니다. 커뮤니티에 쓴 글(달린 댓글까지)과 댓글, 누른
            좋아요도 지웁니다. 되돌릴 수 없습니다.
          </p>
          <p>klmin.dev 계정은 그대로 남습니다. 서버의 백업 사본에서는 7일 안에 사라집니다.</p>
          <div className="tools">
            <button type="button" className="primary" onClick={cancel}>
              취소
            </button>
            <button type="button" onClick={exportBackup}>
              먼저 파일로 내보내기
            </button>
            <button
              type="button"
              onClick={() => {
                cancel();
                void erase();
              }}
            >
              지우기
            </button>
          </div>
        </Modal>
      )}
      {busy && (
        <Modal title={busy}>
          <p>잠시만 기다려 주세요.</p>
        </Modal>
      )}
    </>
  );
}

/** 로그인과 저장에 대해 알릴 것. 읽어 주는 기기가 바뀐 것을 알도록 빈 칸도 둔다 */
export function AccountNotices() {
  const me = useMe();
  const { value: owner } = useStoredValue(copyOwner);
  const { stuck, notices } = useAccountStatus();
  const ended = me?.user === null && owner !== null;
  const shown = notices.filter((item) => item.owner === undefined || item.owner === owner);
  return (
    <div role="status" aria-label="계정 알림" className="account-notices">
      {ended && (
        <p className="reminder">
          로그인이 끝났습니다. 적은 것은 이 브라우저에 남아 있고, 다시 로그인하면 이어서 저장합니다.
        </p>
      )}
      {stuck && <p className="reminder">{stuck}</p>}
      {shown.map((item) => (
        <p key={item.text} className="reminder">
          <span>{item.text}</span>
          <button type="button" onClick={() => accountStatus.dismiss(item)}>
            닫기
          </button>
        </p>
      ))}
    </div>
  );
}
