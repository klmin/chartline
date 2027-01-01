import type { MetadataRoute } from "next";

import { SITE_NAME } from "@/lib/site";

export const dynamic = "force-static";

/** 폰의 홈 화면에 앱처럼 설치할 때 쓴다 */
export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: SITE_NAME,
    short_name: SITE_NAME,
    description: "지지선, 저항선, 분할매수 가격을 그려 주는 주식 차트",
    lang: "ko",
    start_url: "/",
    display: "standalone",
    background_color: "#ffffff",
    theme_color: "#24365e",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icon-maskable.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
