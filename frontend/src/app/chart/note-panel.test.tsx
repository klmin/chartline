// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { NOTE_MAX, notes, NOTES_MAX } from "@/lib/notes";

import { NotePanel } from "./note-panel";

const field = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "이 종목의 메모" });
const write = (value: string) => fireEvent.change(field(), { target: { value } });

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  act(() => notes.update(() => ({})));
  localStorage.clear();
});

it("적는 대로 저장하고, 비우면 지운다. 다른 종목의 메모는 그대로 둔다", () => {
  notes.update(() => ({ MSFT: "그대로" }));
  render(<NotePanel code="AAPL" known />);
  expect(field().maxLength).toBe(NOTE_MAX);
  write("실적 ");
  expect(notes.current().value).toEqual({ MSFT: "그대로", AAPL: "실적" });
  expect(field().value).toBe("실적 "); // 이어서 띄어 쓸 수 있다
  expect(screen.getByText(`3/${NOTE_MAX}자`)).toBeTruthy();
  write("");
  expect(notes.current().value).toEqual({ MSFT: "그대로" });
});

it("다른 탭에서 바뀌면 그 값을 보인다", () => {
  render(<NotePanel code="AAPL" known />);
  write("여기");
  act(() => notes.update(() => ({ AAPL: "저기" })));
  expect(field().value).toBe("저기");
});

it("시세가 없는 종목은 적어 둔 메모가 있을 때만 보인다. 비운 뒤에도 이어서 적을 수 있다", () => {
  const { rerender } = render(<NotePanel code="AAPL" known={false} />);
  expect(screen.queryByRole("region")).toBeNull();
  rerender(<NotePanel code="AAPL" known />);
  write("산 이유");
  rerender(<NotePanel code="AAPL" known={false} />);
  expect(field().value).toBe("산 이유");
  write("");
  expect(field().value).toBe("");
});

it("저장하지 못하면 알린다", () => {
  render(<NotePanel code="AAPL" known />);
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("quota");
  });
  write("산 이유");
  expect(field().value).toBe("산 이유");
  expect(screen.getByRole("status").textContent).toContain("저장하지 못했습니다");
});

it("가득 차면 새로 적지 못하고, 적어 둔 종목은 고칠 수 있다", () => {
  const all = Object.fromEntries(Array.from({ length: NOTES_MAX }, (_, i) => [`S${i}`, "x"]));
  act(() => notes.update(() => all));
  render(<NotePanel code="AAPL" known />);
  expect(screen.queryByRole("textbox")).toBeNull();
  cleanup();
  render(<NotePanel code="S0" known />);
  expect(field().value).toBe("x");
});
