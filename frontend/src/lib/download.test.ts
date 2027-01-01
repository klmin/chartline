// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { handOver } from "./download";

const FILE = new File(["x"], "a.ics", { type: "text/calendar" });
let saved: string[];

beforeEach(() => {
  saved = [];
  vi.stubGlobal("URL", { createObjectURL: () => "blob:x", revokeObjectURL: vi.fn() });
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    saved.push(this.download);
  });
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const browser = (share: () => Promise<void>, standalone?: boolean, canShare = true) =>
  vi.stubGlobal("navigator", { standalone, canShare: () => canShare, share });

it("설치한 아이폰 앱에서만 공유 창을 연다", async () => {
  const share = vi.fn(async () => {});
  browser(share);
  await handOver(FILE);
  expect([share.mock.calls.length, saved]).toEqual([0, ["a.ics"]]);
  browser(share, true);
  await handOver(FILE);
  expect([share.mock.calls.length, saved]).toEqual([1, ["a.ics"]]);
  browser(share, true, false);
  await handOver(FILE);
  expect([share.mock.calls.length, saved]).toEqual([1, ["a.ics", "a.ics"]]);
});

it("공유 창을 닫으면 그만두고, 열지 못하면 내려받는다", async () => {
  browser(() => Promise.reject(new DOMException("", "AbortError")), true);
  await handOver(FILE);
  expect(saved).toEqual([]);
  browser(() => Promise.reject(new DOMException("", "NotAllowedError")), true);
  await handOver(FILE);
  expect(saved).toEqual(["a.ics"]);
});
