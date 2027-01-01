import { readdirSync } from "node:fs";
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";

import { expect, it } from "vitest";

import openapi from "@/lib/api/generated/openapi.json";

it("서버가 세는 화면이 실제 화면과 같다", () => {
  const files = readdirSync(fileURLToPath(new URL("..", import.meta.url)), { recursive: true });
  const pages = files
    .map(String)
    .filter((file) => /(^|\/)page\.tsx$/.test(file))
    .map((file) => `/${dirname(file).replace(/^\.$/, "")}`)
    .filter((path) => !path.startsWith("/admin"));
  // 다르면 backend/app/visit/router.py 의 Page 를 고치고 pnpm api:generate 를 돌린다. 빠진 화면은 "기타"로 세진다
  expect(openapi.components.schemas.Page.enum.toSorted()).toEqual([...pages, "기타"].toSorted());
});
