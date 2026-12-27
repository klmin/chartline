// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";

import { download, withHeader } from "./chart-image";

afterEach(() => vi.restoreAllMocks());

it("차트 위에 제목과 이름 있는 범례를 적는다", () => {
  const texts: [string, number][] = [];
  const context = {
    fillRect: vi.fn(),
    drawImage: vi.fn(),
    scale: vi.fn(),
    fillText: (text: string, x: number) => texts.push([text, x]),
    measureText: () => ({ width: 30 }),
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as never);
  const chart = Object.assign(document.createElement("canvas"), { width: 800, height: 400 });
  const image = withHeader(
    chart,
    "애플 AAPL",
    [{ label: "MA5", color: "red" }, { color: "gray" }, { label: "MA20", color: "green" }],
    { background: "#fff", text: "#000" },
    2,
  );
  expect([image.width, image.height]).toEqual([800, 504]);
  expect(context.drawImage).toHaveBeenCalledWith(chart, 0, 104);
  expect(texts).toEqual([
    ["애플 AAPL", 12],
    ["MA5", 12],
    ["MA20", 54],
  ]);
});

it("범례가 폭을 넘으면 줄을 바꾸고, 차트는 정수 픽셀 자리에 그린다", () => {
  const rows: number[] = [];
  const drawImage = vi.fn();
  const context = {
    fillRect: vi.fn(),
    drawImage,
    scale: vi.fn(),
    fillText: (_: string, _x: number, y: number) => rows.push(y),
    measureText: () => ({ width: 60 }),
  };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as never);
  const chart = Object.assign(document.createElement("canvas"), { width: 220, height: 100 });
  const legend = ["a", "b", "c", "d"].map((label) => ({ label, color: "red" }));
  const image = withHeader(chart, "제목", legend, { background: "#fff", text: "#000" }, 1.1);
  expect(rows).toEqual([20, 42, 42, 62, 62]); // 제목, 두 개씩 두 줄
  expect(drawImage).toHaveBeenCalledWith(chart, 0, 79); // 72 × 1.1 = 79.2
  expect(image.height).toBe(179);
});

it("PNG 파일로 내려받는다", () => {
  const names: string[] = [];
  vi.stubGlobal("URL", { createObjectURL: () => "blob:x", revokeObjectURL: vi.fn() });
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((done) => done(new Blob()));
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    names.push(this.download);
  });
  download(document.createElement("canvas"), "AAPL-2026-12-24.png");
  expect(names).toEqual(["AAPL-2026-12-24.png"]);
  vi.unstubAllGlobals();
});
