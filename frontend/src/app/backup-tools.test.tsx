// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import { notes } from "@/lib/notes";
import { copyOwner } from "@/lib/owned-value";

import { BackupTools } from "./backup-tools";

afterEach(() => {
  cleanup();
  localStorage.clear();
});

it.each([
  ["그대로면 넣는다", "a", { AAPL: "산 이유" }],
  ["바뀌었으면 넣지 않는다", "b", {}],
])("파일을 읽는 사이 계정이 %s", async (_, next, expected) => {
  copyOwner.update(() => "a");
  render(<BackupTools />);
  let read: (text: string) => void = () => {};
  const file = new File([], "backup.json");
  file.text = () => new Promise((resolve) => (read = resolve));
  fireEvent.change(screen.getByLabelText("백업 파일"), { target: { files: [file] } });
  copyOwner.update(() => next);
  const backup = JSON.stringify({ app: "chartline", version: 1, notes: { AAPL: "산 이유" } });
  await act(async () => read(backup));
  expect(notes.current().value).toEqual(expected);
});
