import { type ReactNode, useEffect, useId, useRef } from "react";

/** 답해야 넘어가는 창. onCancel 이 없으면 Esc 로 닫히지 않는다 */
export function Modal({
  title,
  onCancel,
  children,
}: {
  title: string;
  onCancel?: () => void;
  children: ReactNode;
}) {
  const box = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const dialog = box.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={box}
      aria-labelledby={id}
      className="card modal"
      // cancel 만 막으면 Esc 를 두 번 눌렀을 때 닫히는 브라우저가 있다
      onKeyDown={(event) => {
        if (event.key !== "Escape") return;
        event.preventDefault();
        onCancel?.();
      }}
      onCancel={(event) => {
        event.preventDefault();
        onCancel?.();
      }}
    >
      <h2 id={id}>{title}</h2>
      {children}
    </dialog>
  );
}
