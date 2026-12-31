import type { Chart } from "@/lib/api/chart";
import type { Formula } from "@/lib/api/formulas";
import type { ThemeColor } from "@/lib/theme";

export type PriceLine = Chart["lines"][number];
export type LineKind = PriceLine["kind"];
export type FormulaRef = PriceLine["formula"];

/** 색은 phase4-support-resistance.md·phase5-split-buy.md "화면". 어두운 화면에는 같은 계열의 밝은 색을 쓴다 */
export const LINE_KINDS: Record<LineKind, { label: string; color: ThemeColor }> = {
  support: { label: "지지", color: { light: "#2f9e44", dark: "#51cf66" } },
  resistance: { label: "저항", color: { light: "#e03131", dark: "#ff9090" } },
  buy: { label: "매수", color: { light: "#0c8599", dark: "#3bc9db" } }, // 파랑은 하락 봉·현재가 선과 겹친다
  stop: { label: "손절", color: { light: "#6b7480", dark: "#adb5bd" } },
  target: { label: "목표", color: { light: "#364fc7", dark: "#91a7ff" } },
  fibonacci: { label: "되돌림", color: { light: "#a0703c", dark: "#d9a066" } },
  pivot_point: { label: "피벗", color: { light: "#9c36b5", dark: "#e599f7" } },
  volume_profile: { label: "매물대", color: { light: "#827717", dark: "#c0b13a" } },
};

export type LineSetKey =
  "sr" | "buy" | "fib" | "pivot_week" | "pivot_month" | "vp" | "pullback" | "breakout" | "oversold";
export type LineToggles = Record<LineSetKey, boolean>;

export type LineGroup = "zone" | "trade";

/** 켜고 끄는 금액선 묶음. key 는 차트 API 의 쿼리 이름, formula 는 응답 선의 계산식 이름이다. */
export const LINE_SETS: readonly {
  key: LineSetKey;
  label: string;
  formula: string;
  group: LineGroup;
}[] = [
  { key: "sr", label: "지지·저항", formula: "support_resistance", group: "zone" },
  { key: "fib", label: "피보나치", formula: "fibonacci", group: "zone" },
  { key: "pivot_week", label: "피벗(주)", formula: "pivot_week", group: "zone" },
  { key: "pivot_month", label: "피벗(월)", formula: "pivot_month", group: "zone" },
  { key: "vp", label: "매물대", formula: "volume_profile", group: "zone" },
  { key: "buy", label: "분할매수", formula: "split_buy", group: "trade" },
  { key: "pullback", label: "눌림목", formula: "pullback", group: "trade" },
  { key: "breakout", label: "돌파", formula: "breakout", group: "trade" },
  { key: "oversold", label: "과매도 반등", formula: "oversold", group: "trade" },
];

/** 화면에서 금액선을 묶는 이름. 가격대는 어디서 멈출 만한지, 매매 방식은 얼마에 사고팔지를 본다 */
export const LINE_GROUPS: readonly { key: LineGroup; label: string }[] = [
  { key: "zone", label: "가격대" },
  { key: "trade", label: "매매 방식" },
];

export const DEFAULT_LINE_TOGGLES: LineToggles = {
  sr: false,
  buy: false,
  fib: false,
  pivot_week: false,
  pivot_month: false,
  vp: false,
  pullback: false,
  breakout: false,
  oversold: false,
};

/** 계산식 파라미터 중 기본값과 다른 값. 순서는 계산식 목록의 순서다 */
export type LineParams = Readonly<Record<string, number>>;
export type LineSetParams = Partial<Record<LineSetKey, LineParams>>;

/** 입력한 값에서 기본값과 다른 것만 남긴다 */
export function changedParams(
  formula: Formula,
  values: Readonly<Record<string, string | number>>,
): LineParams {
  return Object.fromEntries(
    formula.params
      .map((p) => [p.name, Number(values[p.name] ?? p.default), p.default] as const)
      .filter(([, value, base]) => value !== base)
      .map(([name, value]) => [name, value]),
  );
}

/** API 의 *_params 형식: "steps:4,gap:1.5". 모두 기본값이면 보내지 않는다 */
export function paramsQuery(params: LineParams = {}): string | undefined {
  return (
    Object.entries(params)
      .map(([name, value]) => `${name}:${value}`)
      .join(",") || undefined
  );
}

/** 켠 묶음과 바꾼 파라미터만 쿼리로(순서 고정 → 같은 조합이면 같은 캐시 키) */
export function lineQuery(
  toggles: LineToggles,
  params: LineSetParams = {},
): Record<string, string> {
  return Object.fromEntries(
    LINE_SETS.filter((s) => toggles[s.key]).flatMap(({ key }) => {
      const text = paramsQuery(params[key]);
      return [[key, "true"], ...(text ? [[`${key}_params`, text]] : [])];
    }),
  );
}

export function linesOf(lines: readonly PriceLine[], formula: string): PriceLine[] {
  return lines.filter((line) => line.formula.name === formula);
}

/** 선을 그리지 않을 때 넘긴다(같은 참조라 차트를 다시 만들지 않는다) */
export const NO_LINES: readonly PriceLine[] = [];

/** 켜 둔 묶음의 선. 뺄 것이 없으면 받은 목록을 그대로 준다(같은 참조라 차트를 다시 만들지 않는다) */
export function linesOn(
  lines: readonly PriceLine[] = NO_LINES,
  toggles: LineToggles,
): readonly PriceLine[] {
  const formulas = new Set(LINE_SETS.filter((s) => toggles[s.key]).map((s) => s.formula));
  const on = lines.filter((line) => formulas.has(line.formula.name));
  if (on.length === 0) return NO_LINES;
  return on.length === lines.length ? lines : on;
}

/** 선이 없어 응답에 근거가 없을 때, 계산식 목록의 기본값과 바꾼 값으로 근거를 만든다 */
export function requestedRef(formula: Formula, params: LineParams = {}): FormulaRef {
  return {
    name: formula.name,
    version: formula.version,
    params: Object.fromEntries(formula.params.map((p) => [p.name, params[p.name] ?? p.default])),
  };
}

/** 수평선도 가격축 범위에 넣는다 — 짧은 기간을 볼 때 먼 선이 화면 밖으로 빠지지 않게 */
export function priceRangeWith(
  range: { minValue: number; maxValue: number },
  lines: readonly { price: number }[],
): { minValue: number; maxValue: number } {
  return lines.reduce(
    (r, l) => ({
      minValue: Math.min(r.minValue, l.price),
      maxValue: Math.max(r.maxValue, l.price),
    }),
    range,
  );
}

const PROFILE_TITLES: Record<NonNullable<PriceLine["profile"]>["level"], string> = {
  VAH: "매물대 상단",
  POC: "최다 거래",
  VAL: "매물대 하단",
};

/** 매매 방식 계산식(매수·손절·목표)의 선 이름 앞에 붙인다 — 분할매수의 손절선과 구분된다 */
const TRADE_TITLES: Partial<Record<string, string>> = {
  pullback: "눌림목",
  breakout: "돌파",
  oversold: "반등",
};

/** 차트 축 라벨 옆 제목: "지지 3회", "1차 매수", "손절", "눌림목 목표", "되돌림 38.2%", "주 R1", "최다 거래" */
export function lineTitle(line: PriceLine): string {
  const { label } = LINE_KINDS[line.kind];
  const trade = TRADE_TITLES[line.formula.name];
  if (trade) return `${trade} ${label}`;
  if (line.buy) return `${line.buy.step}차 ${label}`;
  if (line.swing) return `${label} ${Number((line.swing.ratio * 100).toFixed(1))}%`;
  if (line.pivot) return `${line.formula.name === "pivot_month" ? "월" : "주"} ${line.pivot.level}`;
  if (line.profile) return PROFILE_TITLES[line.profile.level];
  return line.kind === "stop" ? label : `${label} ${line.touches}회`;
}

/** 0.0512 → "5.1%" */
export function formatPercent(ratio: number): string {
  return `${(ratio * 100).toFixed(1)}%`;
}

/** 위(높은 가격)부터 — 차트에서 보는 순서와 같다 */
export function byPriceDesc(lines: readonly PriceLine[]): PriceLine[] {
  return [...lines].sort((a, b) => b.price - a.price);
}

/** "left 5 · right 5" */
export function paramsText(params: LineParams): string {
  return Object.entries(params)
    .map(([name, value]) => `${name} ${value}`)
    .join(" · ");
}

/** 계산 근거: "support_resistance v1 · left 5 · right 5 · …"(서버가 준 순서) */
export function formulaText({ name, version, params }: FormulaRef): string {
  return [`${name} v${version}`, paramsText(params)].filter(Boolean).join(" · ");
}

/** 저장한 그림에 적을 계산 근거. 계산식마다 한 줄이고, 끝에 참고값이라고 적는다. 선이 없으면 비운다 */
export function basisNotes(lines: readonly PriceLine[]): string[] {
  const notes = LINE_SETS.flatMap(({ label, formula }) => {
    const [line] = linesOf(lines, formula);
    if (!line) return [];
    const { profile, pivot, as_of } = line;
    const period = profile
      ? `${profile.start_date} ~ ${as_of}`
      : pivot
        ? `${pivot.start_date} ~ ${pivot.end_date}`
        : `${as_of} 종가까지`;
    return [`${label}: ${period} · ${formulaText(line.formula)}`];
  });
  return notes.length > 0
    ? [...notes, "금액선은 규칙으로 계산한 참고값이며 매매 신호가 아닙니다."]
    : [];
}

const formats = new Map<number, Intl.NumberFormat>();

/** 차트가 그릴 때마다 수십 번 부르므로 자릿수마다 하나를 만들어 다시 쓴다 */
function priceFormatOf(precision: number): Intl.NumberFormat {
  let format = formats.get(precision);
  if (!format) {
    format = new Intl.NumberFormat("ko-KR", {
      minimumFractionDigits: precision,
      maximumFractionDigits: precision,
      signDisplay: "negative", // 반올림해 0 이면 "-0" 이 아니라 "0"
    });
    formats.set(precision, format);
  }
  return format;
}

export function formatPrice(price: number, precision: number): string {
  return priceFormatOf(precision).format(price);
}

const CRYPTO = /-(USD|KRW|EUR|JPY|GBP)$/i;

/** 국내 주식(원)은 소수점이 없다. 달러/유로처럼 10 보다 작은 환율은 넷째 자리까지 본다. 10 보다 싼 코인은 유효숫자 네 자리가 보이게 늘린다(서버는 여섯째 자리까지 준다) */
export function pricePrecision(code: string, price?: number): number {
  if (/\.(KS|KQ)$/i.test(code)) return 0;
  if (/=X$/i.test(code) && price && price < 10) return 4;
  if (!CRYPTO.test(code) || !price || price >= 10) return 2;
  return Math.min(6, 3 - Math.floor(Math.log10(price)));
}
