import type { Theme } from "@/lib/theme";

/** 캔버스에 그리는 색. 화면(CSS)의 색은 globals.css 에 있고, 바탕색은 그 --card 와 맞춘다 */
export type ChartColors = {
  background: string;
  text: string;
  grid: string;
  separator: string;
  crosshairLabel: string;
  /** 국내 관례: 오르면 빨강, 내리면 파랑 */
  up: string;
  down: string;
  /** 오른 날의 종가 이름표. 흰 글자가 읽히게 up 보다 어둡거나 같다 */
  upLabel: string;
  /** 이동평균선. 차례로 쓴다. 캔들(빨강·파랑)과 볼린저밴드(회색)의 계열은 넣지 않는다 */
  lines: readonly string[];
  band: string;
  volumeAverage: string;
  /** 분봉의 당일 평균가 */
  vwap: string;
  /** 일목균형표의 다섯 선. 구름은 up·down 으로 칠한다 */
  ichimoku: Record<"conversion" | "base" | "spanA" | "spanB" | "lagging", string>;
  /** 직접 적은 가격 */
  mine: string;
  /** 배당락일의 점 */
  dividend: string;
  /** 실적 발표일의 점 */
  earnings: string;
  rsi: string;
  atr: string;
  /** MACD·%K 와 시그널·%D */
  fast: string;
  slow: string;
  overbought: string;
  oversold: string;
};

/** globals.css 의 글꼴과 맞춘다. 캔버스는 CSS 를 물려받지 않는다 */
export const CHART_FONT = '"Pretendard Variable", system-ui, sans-serif';

export const CHART_COLORS: Record<Theme, ChartColors> = {
  light: {
    background: "#ffffff",
    text: "#5c6675",
    grid: "#f0f2f5",
    separator: "#adb5bd",
    crosshairLabel: "#343a40",
    up: "#e03131",
    down: "#1c7ed6",
    upLabel: "#e03131",
    lines: ["#f08c00", "#2f9e44", "#7048e8", "#1098ad", "#8d5524", "#9c36b5"],
    band: "#868e96",
    volumeAverage: "#fab005",
    vwap: "#d6336c",
    ichimoku: {
      conversion: "#0b7285",
      base: "#a61e4d",
      spanA: "#e8590c",
      spanB: "#1971c2",
      lagging: "#66a80f",
    },
    mine: "#212529",
    dividend: "#9c36b5",
    earnings: "#0ca678",
    rsi: "#7048e8",
    atr: "#0c8599",
    fast: "#1c7ed6",
    slow: "#f08c00",
    overbought: "#fa5252",
    oversold: "#228be6",
  },
  dark: {
    background: "#1b1f26",
    text: "#98a2b1",
    grid: "#242a33",
    separator: "#4f5866",
    crosshairLabel: "#495057",
    up: "#fa5252",
    down: "#4dabf7",
    upLabel: "#e03131",
    lines: ["#ffa94d", "#51cf66", "#b197fc", "#3bc9db", "#c9a27a", "#c0eb75"],
    band: "#adb5bd",
    volumeAverage: "#ffd43b",
    vwap: "#faa2c1",
    ichimoku: {
      conversion: "#66d9e8",
      base: "#f06595",
      spanA: "#ff8787",
      spanB: "#74c0fc",
      lagging: "#a9e34b",
    },
    mine: "#f1f3f5",
    dividend: "#da77f2",
    earnings: "#38d9a9",
    rsi: "#b197fc",
    atr: "#3bc9db",
    fast: "#4dabf7",
    slow: "#ffa94d",
    overbought: "#ff8787",
    oversold: "#74c0fc",
  },
};
