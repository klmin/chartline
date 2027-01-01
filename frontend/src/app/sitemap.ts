import type { MetadataRoute } from "next";

import { PAGES, SITE_URL } from "@/lib/site";
import { stockPath, STOCKS } from "@/lib/stocks";

export const dynamic = "force-static";

export default function sitemap(): MetadataRoute.Sitemap {
  return [...Object.keys(PAGES), ...STOCKS.map(stockPath)].map((path) => ({
    url: new URL(path, SITE_URL).href,
  }));
}
