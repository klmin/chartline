import { countryOf, isCoin } from "./symbol-name";

/**
 * Logo.dev 의 로고 주소(ADR 0041). 키가 없거나 Logo.dev 의 코드와 같은지 모르는 거래소면 undefined.
 * 어디서나 같은 주소를 써서 브라우저가 한 번만 받는다: 가장 큰 그림(42px)의 두 배보다 조금 크게
 */
export function logoUrl(
  code: string,
  key: string | undefined = process.env.NEXT_PUBLIC_LOGO_DEV_KEY,
): string | undefined {
  const token = key?.trim();
  if (!token || !(isCoin(code) || countryOf(code))) return undefined;
  const path = isCoin(code)
    ? `crypto/${encodeURIComponent(code.replace(/-[A-Z]+$/, ""))}`
    : `ticker/${encodeURIComponent(code)}`;
  // 로고가 없으면 Logo.dev 가 만든 글자 그림 대신 404 를 받아 우리 글자를 그대로 둔다
  const query = new URLSearchParams({
    token,
    size: "48",
    retina: "true",
    format: "png",
    theme: "light",
    fallback: "404",
  });
  return `https://img.logo.dev/${path}?${query}`;
}
