import { describe, expect, it } from "vitest";

import { apiBaseUrl } from "./config";

describe("apiBaseUrl", () => {
  it("값이 없으면 로컬 기본값", () => {
    expect(apiBaseUrl(undefined)).toBe("http://localhost:8000");
    expect(apiBaseUrl("  ")).toBe("http://localhost:8000");
  });

  it("끝의 슬래시를 뗀다", () => {
    expect(apiBaseUrl("https://api.example.com//")).toBe("https://api.example.com");
  });

  it("슬래시만 주면 화면과 같은 주소", () => {
    expect(apiBaseUrl("/")).toBe("");
  });
});
