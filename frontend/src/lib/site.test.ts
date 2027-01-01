import { expect, it } from "vitest";

import sitemap from "../app/sitemap";
import { PAGES, pageMetadata, type PagePath } from "./site";
import { STOCKS } from "./stocks";

it("검색에 내보내는 화면마다 자기 주소와 설명이 있고 사이트맵에 들어간다", () => {
  const paths = Object.keys(PAGES) as PagePath[];
  expect(sitemap().map(({ url }) => new URL(url).pathname)).toEqual([
    ...paths,
    ...STOCKS.map(({ slug }) => `/stocks/${slug}`),
  ]);
  for (const path of paths)
    expect(pageMetadata(path)).toMatchObject({
      description: PAGES[path].description,
      alternates: { canonical: path },
      openGraph: { url: path, title: PAGES[path].title },
    });
  expect(new Set(Object.values(PAGES).map(({ description }) => description)).size).toBe(
    paths.length,
  );
});
