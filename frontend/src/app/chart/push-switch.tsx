import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { meQuery } from "@/lib/api/account";
import { pushQuery } from "@/lib/api/push";
import { useStoredValue } from "@/lib/hooks/use-stored-value";
import {
  pushOwner,
  pushSupport,
  type PushTopic,
  pushTopics,
  startPush,
  stopPush,
  stopTopic,
} from "@/lib/push";

const TOPICS: Record<PushTopic, { label: string; meaning: string }> = {
  prices: {
    label: "꺼 놔도 알리기",
    meaning:
      "앱을 닫아도 이 기기로 알립니다. 서버가 1분마다, 장이 끝난 동안에는 5분마다 확인하며 시세가 늦은 만큼 알림도 늦습니다. 잠깐 닿았다 돌아온 것은 놓칠 수 있습니다. 로그아웃하면 꺼집니다.",
  },
  schedule: {
    label: "내 종목 일정 미리 알리기",
    meaning:
      "관심종목과 보유 종목의 실적 발표와 배당락일을 그 전 거래일 아침 8시 30분쯤 이 기기로 알립니다. 배당락일은 알림이 온 날 장이 끝나기 전까지 사면 배당을 받습니다(미국은 그날 밤 장). 국내 종목의 배당락일은 미리 알 수 없을 때가 많아 빠질 수 있고, 한국과 미국이 아닌 종목은 실적 발표만 알립니다. 로그아웃하면 꺼집니다.",
  },
};

/** 앱을 꺼도 오는 알림을 이 기기에서 켜고 끈다(ADR 0053, 0061). 로그인을 쓰지 않는 서버에서는 보이지 않는다 */
export function PushSwitch({ topic }: { topic: PushTopic }) {
  const { data: me } = useQuery({ ...meQuery, staleTime: Infinity });
  if (!me?.login_enabled) return null;
  return me.user ? <Switch userId={me.user.id} topic={topic} /> : <SignedOut />;
}

/** 로그인이 기간이 지나 끝나도 알림은 이어진다. 누구든 이 브라우저에서 끌 수 있어야 한다 */
function SignedOut() {
  const { value: owner } = useStoredValue(pushOwner);
  const [failed, setFailed] = useState(false);
  if (!owner) return <p className="muted">로그인하면 앱을 꺼도 오는 알림을 켤 수 있습니다.</p>;
  return (
    <>
      <p className="muted">로그인은 끝났지만, 앱을 꺼도 오는 알림은 이 브라우저에 켜져 있습니다.</p>
      <button type="button" onClick={() => void stopPush().catch(() => setFailed(true))}>
        이 브라우저의 알림 끄기
      </button>
      {failed && <p role="alert">알림을 끄지 못했습니다. 잠시 뒤 다시 시도하세요.</p>}
    </>
  );
}

function Switch({ userId, topic }: { userId: string; topic: PushTopic }) {
  const { data: info } = useQuery(pushQuery(userId));
  const { value: owner } = useStoredValue(pushOwner);
  const { value: topics } = useStoredValue(pushTopics);
  const { label, meaning } = TOPICS[topic];
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();
  const on = owner === userId && topics?.[topic] === true;
  const support = pushSupport();
  if (!info || support === "no") return null;
  if (support === "install")
    return (
      <p className="muted">
        앱을 꺼도 오는 알림은 이 사이트를 홈 화면에 추가하고 거기서 열면 켤 수 있습니다. 사파리의
        공유 단추에서 &ldquo;홈 화면에 추가&rdquo;를 누르세요.
      </p>
    );

  const toggle = async () => {
    setBusy(true);
    setProblem(undefined);
    try {
      if (on) await stopTopic(userId, topic);
      else if (!(await startPush(userId, topic)))
        setProblem("알림을 허락하지 않아 켜지 못했습니다. 브라우저 설정에서 허락해 주세요.");
    } catch {
      setProblem(`알림을 ${on ? "끄지" : "켜지"} 못했습니다. 잠시 뒤 다시 시도하세요.`);
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <button
        type="button"
        className="toggle"
        aria-pressed={on}
        disabled={busy}
        onClick={() => void toggle()}
      >
        {label}
      </button>
      {on && <p className="muted">{meaning}</p>}
      {problem && <p role="alert">{problem}</p>}
    </>
  );
}
