"use client";

import { Fragment, type ReactNode } from "react";

import { useStoredValue } from "@/lib/hooks/use-stored-value";
import { copyOwner } from "@/lib/owned-value";

/** 다른 탭에서 계정이 바뀌면 안의 화면을 새로 그린다. 앞사람이 적던 것이나 되돌리기가 다음 사람의 것에 들어가지 않는다 */
export function PerAccount({ children }: { children: ReactNode }) {
  const { value: owner } = useStoredValue(copyOwner);
  return <Fragment key={owner}>{children}</Fragment>;
}
