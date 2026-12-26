import { createStoredValue } from "@/lib/stored-value";

export type Theme = "light" | "dark";
/** 밝은 화면과 어두운 화면의 색 한 쌍 */
export type ThemeColor = Readonly<Record<Theme, string>>;

const KEY = "chartline.theme";

/** 사용자가 고른 화면. 고르지 않았으면 null 이고 운영체제 설정을 따른다 */
export const themeChoice = createStoredValue<Theme | null>(KEY, parseTheme);

export function parseTheme(stored: unknown): Theme | null {
  return stored === "light" || stored === "dark" ? stored : null;
}

/**
 * 첫 화면을 그리기 전에 고른 화면을 적용한다(정적 HTML 이라 React 가 뜰 때까지 기다리면 반대 색이 번쩍인다).
 * 저장 형식은 createStoredValue 의 JSON 이다.
 */
export const THEME_SCRIPT = `try{var t=JSON.parse(localStorage.getItem("${KEY}"));if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;

/** 스타일에 쓰는 색. 화면이 바뀌면 브라우저가 알아서 고른다. 캔버스(차트)에는 color[theme] 을 쓴다 */
export function cssColor({ light, dark }: ThemeColor): string {
  return `light-dark(${light}, ${dark})`;
}
