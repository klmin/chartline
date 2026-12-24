import { useQuery } from "@tanstack/react-query";

import { formulaQueries } from "@/lib/api/formulas";

/** 등록된 계산식 하나. 목록은 한 번만 받아 함께 쓴다 */
export function useFormula(name: string) {
  const { data, isError } = useQuery({ ...formulaQueries.all() });
  return { formula: data?.find((f) => f.name === name), isError };
}
