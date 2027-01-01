// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import { copyOwner } from "@/lib/owned-value";
import { sales } from "@/lib/sales";

import { PerAccount } from "./per-account";
import { Sales } from "./sales";

afterEach(() => {
  cleanup();
  localStorage.clear();
});

it("계정이 바뀌면 앞사람이 지운 판 기록을 되돌릴 수 없다", () => {
  copyOwner.update(() => "a");
  sales.update(() => [
    {
      id: "1",
      code: "AAPL",
      name: "Apple",
      date: "2026-01-02",
      quantity: 2,
      cost: 100,
      price: 150,
    },
  ]);
  render(
    <PerAccount>
      <Sales />
    </PerAccount>,
  );
  fireEvent.click(screen.getByRole("button", { name: "2026-01-02 Apple 판 기록 지우기" }));
  expect(screen.getByRole("button", { name: "되돌리기" })).toBeTruthy();
  act(() => copyOwner.update(() => "b"));
  expect(screen.queryByRole("button", { name: "되돌리기" })).toBeNull();
});
