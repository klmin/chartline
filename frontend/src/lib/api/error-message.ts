import { ApiError } from "./client";

export function isNotFound(error: Error | null): boolean {
  return error instanceof ApiError && error.status === 404;
}

/** 종목 하나를 묻는 API 의 실패를 화면 문구로 */
export function errorMessage(error: Error, fallback: string): string {
  if (!(error instanceof ApiError)) return fallback;
  if (isNotFound(error)) return "종목을 찾지 못했습니다";
  if (error.status === 502) return "시세를 받지 못했습니다. 잠시 뒤 다시 시도하세요";
  if (error.status === 429) return "요청이 너무 많습니다. 1분쯤 뒤 다시 시도하세요";
  if (error.status === 422)
    return "서버가 받지 않는 종목 코드이거나 설정값입니다. 바꾼 설정이 있으면 기본값으로 되돌려 보세요";
  return error.message;
}
