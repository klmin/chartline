import { type FormEvent, useState } from "react";

import { CHART_COLORS, type ChartColors } from "@/lib/chart-colors";
import { useTheme } from "@/lib/hooks/use-theme";
import {
  colorOf,
  type Indicator,
  type IndicatorColors,
  type IndicatorParams,
  INDICATORS,
  lineColor,
  type Toggles,
} from "@/lib/indicators";

const LINES = 6; // 이평 하나에 그을 수 있는 선. 서버도 여섯 개까지 받는다

export type IndicatorLook = { params: IndicatorParams; colors: IndicatorColors };

/** 켠 지표의 숫자와 색. "적용"을 눌러야 다시 계산한다 */
export function IndicatorSettings({
  toggles,
  params,
  colors,
  onApply,
}: IndicatorLook & {
  toggles: Toggles;
  onApply: (look: IndicatorLook) => void;
}) {
  const [draft, setDraft] = useState<Record<string, string>>({}); // 아직 적용하지 않은 입력
  const [problem, setProblem] = useState<string>();
  const palette = CHART_COLORS[useTheme()];
  const shown = INDICATORS.filter(({ key }) => toggles[key]);
  const changed = INDICATORS.filter((item) => params[item.key] || ownColors(item, colors).length);

  const apply = (look: IndicatorLook) => {
    setDraft({});
    setProblem(undefined);
    onApply(look);
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const next = shown.map((item) => read(item, { params, colors }, draft, palette));
    const wrong = shown.find((item, i) => !isAscending(item, next[i]!.param));
    if (wrong) {
      const names = wrong.fields.slice(0, wrong.ascending).map(({ label }) => label);
      setProblem(`${wrong.label}: ${names.join(" < ")} 순서로 커야 합니다`);
      return;
    }
    const kept = Object.entries(colors).filter(
      ([id]) => !shown.some((item) => ownColors(item, colors).includes(id)),
    );
    apply({
      params: Object.fromEntries(
        INDICATORS.flatMap(({ key, param }) => {
          const at = shown.findIndex((item) => item.key === key);
          const value = at < 0 ? params[key] : next[at]!.param;
          return value && value !== param ? [[key, value]] : [];
        }),
      ),
      colors: Object.fromEntries([...kept, ...next.flatMap((item) => item.colors)]),
    });
  };
  const edit = (name: string) => ({
    onChange: (event: { target: { value: string } }) =>
      setDraft((d) => ({ ...d, [name]: event.target.value })),
  });

  return (
    <details className="line-settings">
      <summary>
        지표 숫자·색 바꾸기(
        {changed.length > 0 ? `바꿈: ${changed.map(({ label }) => label).join("·")}` : "기본값"})
      </summary>
      <form onSubmit={submit} aria-label="지표 숫자·색 바꾸기" className="indicator-settings">
        {shown.length === 0 && <p>위에서 지표를 켜면 여기에서 바꿀 수 있습니다.</p>}
        {shown.map((item) => {
          const { key, label, param, fields, lines } = item;
          const values = (params[key] ?? param).split(",");
          const number = (
            name: string,
            { min, max, step = 1 }: (typeof fields)[number],
            i: number,
          ) => (
            <input
              type="number"
              aria-label={name}
              required={lines === undefined}
              {...{ min, max, step }}
              value={draft[`${key}${i}`] ?? values[i] ?? ""}
              {...edit(`${key}${i}`)}
            />
          );
          const color = (name: string, draftName: string, value: string) => (
            <input
              type="color"
              aria-label={`${name} 색`}
              value={draft[draftName] ?? value}
              {...edit(draftName)}
            />
          );
          return (
            <fieldset key={key}>
              <legend>
                {label} <small>{hint(item)}</small>
              </legend>
              {lines === undefined
                ? [
                    ...fields.map((field, i) => (
                      <label key={field.label}>
                        {field.label}
                        {number(`${label} ${field.label}`, field, i)}
                      </label>
                    )),
                    ...item.colors.map(({ id, label: name, base }) => (
                      <label key={id}>
                        {name} 색
                        {color(
                          `${label} ${name}`,
                          `color:${id}`,
                          colorOf(colors, id, base(palette)),
                        )}
                      </label>
                    )),
                  ]
                : Array.from({ length: LINES }, (_, i) => (
                    <span key={i}>
                      {number(`${label} ${i + 1}`, fields[0]!, i)}
                      {color(
                        `${label} ${i + 1}`,
                        `color:${key}${i}`,
                        colorOf(colors, `${key}${values[i]}`, lineColor(palette, lines, i)),
                      )}
                    </span>
                  ))}
            </fieldset>
          );
        })}
        {problem && <p role="alert">{problem}</p>}
        <div>
          <button type="submit">적용</button>{" "}
          <button type="button" onClick={() => apply({ params: {}, colors: {} })}>
            모두 기본값으로
          </button>
        </div>
      </form>
    </details>
  );
}

const hint = ({ fields, lines, param }: Indicator) =>
  fields.length === 0
    ? ""
    : lines === undefined
      ? `기본 ${param.replaceAll(",", "·")}`
      : `${fields[0]!.min}~${fields[0]!.max} · 여섯 개까지, 안 쓰는 칸은 비웁니다 · 기본 ${param.replaceAll(",", "·")}`;

/** 이 지표의 선 가운데 색을 바꾼 것 */
const ownColors = ({ key, lines, colors }: Indicator, own: IndicatorColors) =>
  Object.keys(own).filter((id) =>
    lines === undefined
      ? colors.some((color) => color.id === id)
      : id.startsWith(key) && /^\d+$/.test(id.slice(key.length)),
  );

const isAscending = ({ ascending = 0 }: Indicator, param: string) =>
  param
    .split(",")
    .slice(0, ascending)
    .every((value, i, all) => i === 0 || Number(all[i - 1]) < Number(value));

/** 적용한 값에 입력을 얹어, 서버에 보낼 숫자와 바꾼 색을 읽는다 */
function read(
  { key, param, fields, lines, colors }: Indicator,
  applied: IndicatorLook,
  draft: Record<string, string>,
  palette: ChartColors,
): { param: string; colors: [id: string, color: string][] } {
  const values = (applied.params[key] ?? param).split(",");
  const at = (i: number) => draft[`${key}${i}`] ?? values[i] ?? "";
  if (lines === undefined)
    return {
      param: fields.map((_, i) => Number(at(i))).join(","),
      colors: colors.flatMap(({ id, base }) => {
        const color = picked(draft[`color:${id}`], applied.colors[id], base(palette));
        return color ? [[id, color]] : [];
      }),
    };
  // 서버처럼 짧은 것부터, 같은 기간은 하나만 둔다. 기간을 고쳐도 그 칸에서 고른 색은 따라간다
  const rows = new Map<number, number>(); // 기간 → 적은 칸
  for (let i = 0; i < LINES; i++) if (at(i)) rows.set(Number(at(i)), i);
  const periods = [...rows.keys()].toSorted((a, b) => a - b);
  return {
    param: periods.join(",") || param, // 모두 비우면 기본값이다
    colors: periods.flatMap((n, i) => {
      const row = rows.get(n)!;
      const color = picked(
        draft[`color:${key}${row}`],
        applied.colors[`${key}${values[row]}`],
        lineColor(palette, lines, i),
      );
      return color ? [[`${key}${n}`, color]] : [];
    }),
  };
}

/** 기본 색을 고르면 되돌린 것으로 본다. 건드리지 않은 색은 둔다 — 다른 화면 모드의 기본 색일 수 있다 */
const picked = (chosen: string | undefined, applied: string | undefined, base: string) =>
  chosen === undefined ? applied : chosen === base ? undefined : chosen;
