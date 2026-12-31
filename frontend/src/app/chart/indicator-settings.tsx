import { type FormEvent, useState } from "react";

import { type IndicatorParams, INDICATORS } from "@/lib/indicators";

const averageNames = ["ma0", "ma1", "ma2", "ma3", "ma4", "ma5"]; // 서버가 여섯 개까지 받는다
const paramOf = (params: IndicatorParams, key: "ma" | "bb" | "rsi") =>
  params[key] ?? INDICATORS.find((i) => i.key === key)!.param;

/** 이동평균·볼린저밴드·RSI 의 기간. "적용"을 눌러야 다시 계산한다. 범위는 서버(indicator_params.py)가 다시 검사한다 */
export function IndicatorSettings({
  params,
  onApply,
}: {
  /** 적용한 값 중 기본값과 다른 것 */
  params: IndicatorParams;
  onApply: (params: IndicatorParams) => void;
}) {
  const [draft, setDraft] = useState<Record<string, string>>({}); // 아직 적용하지 않은 입력
  const [period = "", k = ""] = paramOf(params, "bb").split(",");
  const averages = paramOf(params, "ma").split(",");
  const values: Record<string, string> = {
    ...Object.fromEntries(averageNames.map((name, i) => [name, averages[i] ?? ""])),
    ...{ period, k, rsi: paramOf(params, "rsi") },
    ...draft,
  };

  const apply = (next: IndicatorParams) => {
    setDraft({});
    onApply(next);
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const periods = averageNames.flatMap((name) => (values[name] ? [Number(values[name])] : []));
    const next = {
      // 비워 두면 기본값이다. 서버처럼 짧은 것부터, 같은 기간은 하나만 둔다
      ma: [...new Set(periods)].toSorted((a, b) => a - b).join(","),
      bb: `${Number(values.period)},${Number(values.k)}`,
      rsi: String(Number(values.rsi)),
    };
    apply(
      Object.fromEntries(
        INDICATORS.flatMap(({ key, param }) => {
          const value = key in next ? next[key as keyof typeof next] : params[key];
          return value && value !== param ? [[key, value]] : [];
        }),
      ),
    );
  };
  const input = (name: string, range: { min: number; max: number; step?: number }) => ({
    type: "number",
    step: 1,
    ...range,
    value: values[name],
    onChange: (e: { target: { value: string } }) =>
      setDraft((d) => ({ ...d, [name]: e.target.value })),
  });

  const changed = INDICATORS.flatMap(({ key, label }) => (params[key] ? [label] : []));
  return (
    <details className="line-settings">
      <summary>
        지표 기간 설정({changed.length > 0 ? `바꿈: ${changed.join("·")}` : "기본값"})
      </summary>
      <form onSubmit={submit} aria-label="지표 기간 설정">
        <fieldset>
          <legend>
            이동평균 기간{" "}
            <small>2~250 · 여섯 개까지, 안 쓰는 칸은 비웁니다 · 기본 5·20·60·120</small>
          </legend>
          {averageNames.map((name, i) => (
            <input
              key={name}
              aria-label={`이동평균 ${i + 1}`}
              {...input(name, { min: 2, max: 250 })}
            />
          ))}
        </fieldset>
        <label>
          <span>
            볼린저밴드 기간 <small>2~250 · 기본 20</small>
          </span>
          <input required {...input("period", { min: 2, max: 250 })} />
        </label>
        <label>
          <span>
            볼린저밴드 배수 <small>표준편차의 몇 배 · 0.5~5 · 기본 2</small>
          </span>
          <input required {...input("k", { min: 0.5, max: 5, step: 0.1 })} />
        </label>
        <label>
          <span>
            RSI 기간 <small>2~100 · 기본 14</small>
          </span>
          <input required {...input("rsi", { min: 2, max: 100 })} />
        </label>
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
