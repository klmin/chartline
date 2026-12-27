// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";

import { annotate, download } from "./chart-image";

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
  const image = annotate(
    chart,
    {
      title: "애플 AAPL",
      legend: [
        { label: "MA5", color: "red" },
        { color: "gray" },
        { label: "MA20", color: "green" },
      ],
      notes: [],
    },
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

it("범례와 계산 근거가 폭을 넘으면 줄을 바꾸고, 차트는 정수 픽셀 자리에 그린다", () => {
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
  const image = annotate(
    chart,
    { title: "제목", legend, notes: ["근거 한 줄", "안내"] },
    { background: "#fff", text: "#000" },
    1.1,
  );
  expect(rows.slice(0, 5)).toEqual([20, 42, 42, 62, 62]); // 제목, 두 개씩 두 줄
  // 차트 아래(179 ÷ 1.1 = 162.7)에 근거. 폭에 한 낱말씩 들어가 네 줄이고, 적은 것끼리 이어진다
  expect(rows.slice(5).map(Math.round)).toEqual([179, 199, 219, 239]);
  expect(drawImage).toHaveBeenCalledWith(chart, 0, 79); // 72 × 1.1 = 79.2
  expect(image.height).toBe(179 + 101); // (네 줄 80 + 여백 12) × 1.1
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
