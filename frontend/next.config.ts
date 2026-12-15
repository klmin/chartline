import type { NextConfig } from "next";

// ADR 0006: 정적 내보내기만 쓴다. 서버 기능(Route Handlers, Server Actions, 동적 경로, 이미지 최적화)을 쓰면 빌드가 실패한다.
// Cache Components·Partial Prefetching 은 정적 내보내기와 함께 쓸 수 없어 끈다.
const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
  cacheComponents: false,
  partialPrefetching: false,
};

export default nextConfig;
