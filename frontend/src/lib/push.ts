import { deletePush, pushInfo, putPush } from "@/lib/api/push";
import { createStoredValue } from "@/lib/stored-value";

/** 이 브라우저로 알림을 받는 사람(user.id, ADR 0053). 로그인이 끝나도 남아 다시 로그인하면 이어진다 */
export const pushOwner = createStoredValue("chartline.push", (stored) =>
  typeof stored === "string" && stored ? stored : null,
);

export type PushSupport = "ok" | "install" | "no";

/** 아이폰과 아이패드는 홈 화면에 설치한 앱에서만 된다 */
export function pushSupport(): PushSupport {
  if ("serviceWorker" in navigator && "PushManager" in window && "Notification" in window)
    return "ok";
  const apple =
    /iPhone|iPad/.test(navigator.userAgent) ||
    (navigator.userAgent.includes("Macintosh") && navigator.maxTouchPoints > 1);
  return apple ? "install" : "no";
}

const toText = (bytes: ArrayBuffer | null) =>
  btoa(String.fromCharCode(...new Uint8Array(bytes ?? new ArrayBuffer())))
    .replaceAll("+", "-")
    .replaceAll("/", "_")
    .replaceAll("=", "");

async function current(): Promise<PushSubscription | null> {
  const registration = await navigator.serviceWorker?.getRegistration();
  return (await registration?.pushManager?.getSubscription()) ?? null;
}

const STEP_MS = 10_000;

/** 브라우저의 등록은 푸시 서버가 막힌 망에서 끝나지 않는다. 기다리는 로그아웃까지 멈추지 않게 끊는다 */
const inTime = <T>(work: Promise<T>): Promise<T> =>
  Promise.race([
    work,
    new Promise<never>((_, reject) => setTimeout(() => reject(new Error("늦다")), STEP_MS)),
  ]);

/** 이 브라우저를 등록하고 서버에 알린다. 서버의 키가 바뀌었으면 새로 등록한다 */
async function register(userId: string): Promise<void> {
  const { public_key } = await inTime(pushInfo());
  await inTime(navigator.serviceWorker.register("/sw.js"));
  const { pushManager } = await inTime(navigator.serviceWorker.ready);
  let subscription = await pushManager.getSubscription();
  if (subscription && toText(subscription.options.applicationServerKey) !== public_key) {
    await subscription.unsubscribe();
    subscription = null;
  }
  subscription ??= await inTime(
    pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: public_key }),
  );
  const { endpoint, keys } = subscription.toJSON();
  await putPush({
    user_id: userId,
    endpoint: endpoint!,
    keys: { p256dh: keys!.p256dh!, auth: keys!.auth! },
  });
}

/** 켜기와 끄기가 겹치면 지운 것이 다시 등록된다. 다른 탭까지 한 번에 하나만 한다 */
const oneAtATime = <T>(work: () => Promise<T>): Promise<T> =>
  navigator.locks ? (navigator.locks.request("chartline.push", work) as Promise<T>) : work();

/** 서버와 브라우저 가운데 한쪽만 지워도 오지 않는다. 둘 다 못 지우면 켜진 것으로 두고 던진다 */
async function unregister(): Promise<void> {
  const subscription = await current();
  if (subscription) {
    const ends = [deletePush(subscription.endpoint), subscription.unsubscribe()];
    const done = await Promise.allSettled(ends);
    if (done.every(({ status }) => status === "rejected")) throw new Error("알림을 끄지 못했다");
  }
  pushOwner.update(() => null);
}

/** 누른 순간에 불러야 허락을 물을 수 있다. 허락하지 않으면 false */
export async function startPush(userId: string): Promise<boolean> {
  if ((await Notification.requestPermission()) !== "granted") return false;
  await oneAtATime(async () => {
    try {
      await register(userId);
      pushOwner.update(() => userId);
    } catch (error) {
      pushOwner.update(() => userId); // 서버는 적었는데 답만 잃었을 수 있다
      await unregister();
      throw error;
    }
  });
  return true;
}

export const stopPush = () => oneAtATime(unregister);

/** 로그인한 채로 열 때마다 이어 간다. 다른 사람이 켜 둔 것이거나 브라우저가 지웠으면 끈다 */
export const keepPush = (userId: string) =>
  oneAtATime(async () => {
    try {
      const registered = await current();
      const owner = pushOwner.current().value;
      if (!registered && owner === null) return;
      if (owner !== userId || Notification.permission !== "granted" || !registered)
        await unregister();
      else await register(userId);
    } catch {
      // 연결이 끊겼다. 서버에는 전에 등록한 것이 남아 있고 다음에 열 때 다시 한다
    }
  });
