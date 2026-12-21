import type { components } from "@/lib/api/generated/schema";

import { apiGet } from "./client";

/** 등록된 계산식과 파라미터(기본값·범위) */
export type Formula = components["schemas"]["FormulaOut"];

export function listFormulas(signal?: AbortSignal): Promise<Formula[]> {
  return apiGet<Formula[]>("/api/formulas", {}, signal);
}

export const formulaQueries = {
  // 서버 배포가 바뀌기 전에는 변하지 않는다
  all: () => ({
    queryKey: ["formulas"] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) => listFormulas(signal),
    staleTime: Infinity,
  }),
};
