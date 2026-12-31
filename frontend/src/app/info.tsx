"use client";

import {
  type ReactNode,
  type Ref,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

const WIDTH = 320;
const MARGIN = 12;
const GAP = 6;
let closeShown: (() => void) | undefined; // 한 번에 하나만 연다
const LEAVE_MS = 150; // 단추에서 설명으로 마우스를 옮기는 사이에 닫히지 않게 한다

/** 단추가 화면 아래쪽에 있으면 위로 연다. 어느 쪽이든 화면을 넘지 않는다 */
function place(tip: HTMLElement, button: HTMLElement) {
  const { top, bottom, left, width } = button.getBoundingClientRect();
  const { clientWidth, clientHeight } = document.documentElement;
  const size = Math.min(WIDTH, clientWidth - 2 * MARGIN);
  const above = top > clientHeight / 2;
  const x = Math.min(left + width / 2 - size / 2, clientWidth - size - MARGIN);
  Object.assign(tip.style, {
    width: `${size}px`,
    left: `${Math.max(x, MARGIN)}px`,
    top: above ? "auto" : `${bottom + GAP}px`,
    bottom: above ? `${clientHeight - top + GAP}px` : "auto",
    maxHeight: `${(above ? top : clientHeight - bottom) - GAP - MARGIN}px`,
  });
}

/** 길어서 늘 펼쳐 두지 않는 설명. 마우스를 올리면 열리고, 누르면(휴대폰·자판) 닫을 때까지 남는다 */
export function Info({ about, children }: { about: string; children: ReactNode }) {
  const id = useId();
  const root = useRef<HTMLSpanElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const tip = useRef<HTMLDivElement>(null);
  const leaving = useRef<ReturnType<typeof setTimeout>>(undefined);
  const [open, setOpen] = useState<false | "hover" | "pinned">(false);
  const shown = open !== false;

  useLayoutEffect(() => {
    if (!shown || !tip.current || !button.current) return;
    const element = tip.current;
    place(element, button.current);
    element.showPopover?.(); // 스크롤하는 칸 안에서도 잘리지 않게 맨 위층에 띄운다
    return () => element.hidePopover?.();
  }, [shown]);
  useEffect(() => {
    if (!shown) return;
    const close = () => setOpen(false);
    closeShown?.();
    closeShown = close;
    const closeOutside = (event: Event) => {
      if (!(event.target instanceof Node && root.current?.contains(event.target))) close();
    };
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && close();
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("focusin", closeOutside);
    document.addEventListener("scroll", closeOutside, true); // 단추만 움직이고 설명은 남는다
    document.addEventListener("keydown", onKey);
    return () => {
      if (closeShown === close) closeShown = undefined;
      document.removeEventListener("pointerdown", closeOutside);
      document.removeEventListener("focusin", closeOutside);
      document.removeEventListener("scroll", closeOutside, true);
      document.removeEventListener("keydown", onKey);
    };
  }, [shown]);
  useEffect(() => () => clearTimeout(leaving.current), []);

  return (
    <span
      ref={root}
      className="info"
      onPointerEnter={({ pointerType }) => {
        clearTimeout(leaving.current);
        if (pointerType === "mouse") setOpen((now) => now || "hover");
      }}
      onPointerLeave={() => {
        leaving.current = setTimeout(
          () => setOpen((now) => (now === "hover" ? false : now)),
          LEAVE_MS,
        );
      }}
    >
      <button
        ref={button}
        type="button"
        aria-label={`${about} 설명`}
        aria-expanded={shown}
        aria-controls={id}
        onClick={() => setOpen((now) => (now === "pinned" ? false : "pinned"))}
      >
        <svg viewBox="0 0 16 16" aria-hidden="true">
          <circle cx="8" cy="8" r="6.5" />
          <path d="M8 7.2v4M8 4.6v.4" />
        </svg>
      </button>
      <div ref={tip} id={id} popover="manual">
        {children}
      </div>
    </span>
  );
}

/** 카드의 제목과 그 설명 */
export function InfoTitle({
  title,
  level: Heading = "h2",
  titleRef,
  children,
}: {
  title: string;
  level?: "h2" | "h3";
  /** 누른 단추가 사라질 때 초점을 받을 제목 */
  titleRef?: Ref<HTMLHeadingElement>;
  children: ReactNode;
}) {
  return (
    <div className="info-title">
      <Heading ref={titleRef} tabIndex={titleRef ? -1 : undefined}>
        {title}
      </Heading>
      <Info about={title}>{children}</Info>
    </div>
  );
}
