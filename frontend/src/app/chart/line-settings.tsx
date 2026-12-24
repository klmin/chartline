import { type FormEvent, useState } from "react";

import { useFormula } from "@/lib/hooks/use-formula";
import { changedParams, type LineParams, paramsText } from "@/lib/price-lines";

/** 금액선 묶음 하나의 계산식 설정. 입력 칸은 서버의 계산식 목록에서 만든다. "적용"을 눌러야 다시 계산한다 */
export function LineSettings({
  label,
  formula: name,
  params,
  onApply,
}: {
  label: string;
  formula: string;
  /** 적용한 값 중 기본값과 다른 것 */
  params: LineParams;
  onApply: (params: LineParams) => void;
}) {
  const { formula, isError } = useFormula(name);
  const [draft, setDraft] = useState<Record<string, string>>({}); // 아직 적용하지 않은 입력
  if (isError) return <p>{label} 설정을 불러오지 못했습니다</p>;
  if (!formula?.params.length) return null;

  const apply = (next: LineParams) => {
    setDraft({});
    onApply(next);
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    apply(changedParams(formula, { ...params, ...draft }));
  };

  return (
    <details className="line-settings">
      <summary>
        {label} 설정({paramsText(params) || "기본값"})
      </summary>
      <form onSubmit={submit} aria-label={`${label} 설정`}>
        {formula.params.map((p) => (
          <label key={p.name}>
            <span>
              {p.description}{" "}
              <small>
                {p.name} · {p.min}~{p.max} · 기본 {p.default}
              </small>
            </span>
            <input
              type="number"
              required
              min={p.min}
              max={p.max}
              step={p.integer ? 1 : 0.01}
              value={draft[p.name] ?? params[p.name] ?? p.default}
              onChange={(e) => setDraft((d) => ({ ...d, [p.name]: e.target.value }))}
            />
          </label>
        ))}
        <div>
          <button type="submit">적용</button>{" "}
          <button type="button" onClick={() => apply({})}>
            기본값으로
          </button>
        </div>
      </form>
    </details>
  );
}
