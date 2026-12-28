// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import { notes, NOTES_MAX } from "@/lib/notes";

import { NotePanel } from "./note-panel";

const field = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "이 종목의 메모" });
const save = (value: string) => {
  fireEvent.change(field(), { target: { value } });
  fireEvent.click(screen.getByRole("button", { name: "저장" }));
};

afterEach(() => {
  cleanup();
  localStorage.clear();
});

it("적고, 비우면 지운다. 다른 종목의 메모는 그대로 둔다", () => {
  notes.update(() => ({ MSFT: "그대로" }));
  render(<NotePanel code="AAPL" />);
  save("실적 발표 뒤에 다시 보기 ");
  expect(notes.current().value).toEqual({ MSFT: "그대로", AAPL: "실적 발표 뒤에 다시 보기" });
  expect(field().value).toBe("실적 발표 뒤에 다시 보기");
  expect(screen.getByRole("status").textContent).toBe("적었습니다.");

  save("");
  expect(notes.current().value).toEqual({ MSFT: "그대로" });
  expect(screen.getByRole("status").textContent).toBe("비웠습니다.");
});

it("가득 차면 새로 적지 못하고, 적어 둔 종목은 고칠 수 있다", () => {
  const all = Object.fromEntries(Array.from({ length: NOTES_MAX }, (_, i) => [`S${i}`, "x"]));
  act(() => notes.update(() => all));
  render(<NotePanel code="AAPL" />);
  expect(screen.queryByRole("textbox")).toBeNull();
  cleanup();
  render(<NotePanel code="S0" />);
  expect(field().value).toBe("x");
});
