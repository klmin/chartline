import { type RefObject, useSyncExternalStore } from "react";

const subscribe = (notify: () => void) => {
  document.addEventListener("fullscreenchange", notify);
  return () => document.removeEventListener("fullscreenchange", notify);
};

/** target 을 화면에 가득 채운다. Esc 로도 나온다. 지원하지 않는 브라우저(아이폰)에는 두지 않는다 */
export function FullscreenButton({ target }: { target: RefObject<HTMLElement | null> }) {
  const supported = useSyncExternalStore(
    subscribe,
    () => document.fullscreenEnabled,
    () => false,
  );
  const full = useSyncExternalStore(
    subscribe,
    () => document.fullscreenElement !== null,
    () => false,
  );
  if (!supported) return null;
  const toggle = () => (full ? document.exitFullscreen() : target.current?.requestFullscreen());
  return (
    <button
      type="button"
      onClick={() => void toggle()?.catch(() => undefined)} // 거절되면 그대로 둔다
    >
      {full ? "전체 화면 끝내기" : "전체 화면"}
    </button>
  );
}
