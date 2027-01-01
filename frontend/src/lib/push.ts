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

/** 이 브라우저를 등록하고 서버에 알린다. 서버의 키가 바뀌었으면 새로 등록한다 */
async function register(userId: string): Promise<void> {
  const { public_key } = await pushInfo();
  await navigator.serviceWorker.register("/sw.js");
  const { pushManager } = await navigator.serviceWorker.ready;
  let subscription = await pushManager.getSubscription();
  if (subscription && toText(subscription.options.applicationServerKey) !== public_key) {
    await subscription.unsubscribe();
    subscription = null;
  }
  subscription ??= await pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: public_key,
  });
  const { endpoint, keys } = subscription.toJSON();
  await putPush({
    user_id: userId,
    endpoint: endpoint!,
    keys: { p256dh: keys!.p256dh!, auth: keys!.auth! },
  });
}

/** 누른 순간에 불러야 허락을 물을 수 있다. 허락하지 않으면 false */
export async function startPush(userId: string): Promise<boolean> {
  if ((await Notification.requestPermission()) !== "granted") return false;
  await register(userId);
  pushOwner.update(() => userId);
  return true;
}

/** 서버에 알리지 못해도 이 브라우저에서는 끊는다. 서버는 다음에 보낼 때 알고 지운다 */
export async function stopPush(): Promise<void> {
  if (pushOwner.current().value === null) return;
  try {
    const subscription = await current();
    if (subscription) {
      await deletePush(subscription.endpoint).catch(() => {});
      await subscription.unsubscribe();
    }
  } catch {
    // 브라우저가 이미 지웠다
  }
  pushOwner.update(() => null);
}

/** 로그인한 채로 열 때마다 이어 간다. 다른 사람이 켜 둔 것이거나 브라우저가 지웠으면 끈다 */
export async function keepPush(userId: string): Promise<void> {
  const owner = pushOwner.current().value;
  if (owner === null) return;
  try {
    if (owner !== userId || Notification.permission !== "granted" || !(await current()))
      await stopPush();
    else await register(userId);
  } catch {
    // 연결이 끊겼다. 서버에는 전에 등록한 것이 남아 있고 다음에 열 때 다시 한다
  }
}
