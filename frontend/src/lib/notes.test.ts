import { expect, it } from "vitest";

import { mergeNotes, NOTE_MAX, NOTES_MAX, parseNotes, setNote } from "./notes";

it("형식이 틀리거나 빈 것을 버린다", () => {
  expect(parseNotes({ AAPL: " 실적 ", "a b": "x", MSFT: "  ", TSLA: 1 })).toEqual({ AAPL: "실적" });
  for (const broken of [null, 3, [1]]) expect(parseNotes(broken)).toEqual({});
  expect(parseNotes({ A: "가".repeat(NOTE_MAX + 1) }).A).toHaveLength(NOTE_MAX);
});

it("적고, 고치고, 비우면 지운다", () => {
  const one = setNote({}, "AAPL", "첫 줄\n둘째 줄");
  expect(one).toEqual({ AAPL: "첫 줄\n둘째 줄" });
  expect(setNote(one, "AAPL", "고침")).toEqual({ AAPL: "고침" });
  expect(setNote(one, "AAPL", " ")).toEqual({});
});

it("합칠 때 지금 것을 남기고, 가득 차면 더하지 않는다", () => {
  expect(mergeNotes({ A: "지금" }, { A: "파일", B: "새것" })).toEqual({ A: "지금", B: "새것" });
  const full = Object.fromEntries(Array.from({ length: NOTES_MAX }, (_, i) => [`S${i}`, "x"]));
  for (const code of ["NEW", "1234"]) {
    expect(mergeNotes(full, { [code]: "x" })).toEqual(full);
    expect(setNote(full, code, "x")).toEqual(full);
  }
});
