const DEFAULT_API_BASE_URL = "http://localhost:8000";

/** 백엔드 주소. 끝의 `/` 를 떼어 경로를 붙이기 쉽게 한다. `/` 만 주면 화면과 같은 주소를 쓴다(빈 문자열). */
export function apiBaseUrl(
  value: string | undefined = process.env.NEXT_PUBLIC_API_BASE_URL,
): string {
  return (value?.trim() || DEFAULT_API_BASE_URL).replace(/\/+$/, "");
}
