// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { copyOwner } from "@/lib/owned-value";
import { accountStatus } from "@/lib/account-status";
import { backupState } from "@/lib/backup-reminder";
import { saveFile } from "@/lib/download";
import { notes } from "@/lib/notes";

import { BackupReminder, LastExport } from "./backup-reminder";

vi.mock("@/lib/download", () => ({ saveFile: vi.fn() }));

const on = (day: string) => vi.setSystemTime(new Date(`${day}T12:00:00`));
const show = () => {
  cleanup();
  render(
    <>
      <BackupReminder />
      <LastExport />
    </>,
  );
};
const text = () => screen.queryByRole("status")?.textContent;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  on("2026-12-29");
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  localStorage.clear();
  vi.mocked(saveFile).mockClear();
});

describe("BackupReminder", () => {
  it("적은 것이 없으면 아무것도 적지 않는다", () => {
    show();
    expect(text()).toBeUndefined();
    expect(localStorage.getItem("chartline.backup")).toBeNull();
  });

  it("처음에는 7일 뒤, 내보낸 뒤에는 30일이 지나고 바뀌었을 때 알린다", () => {
    notes.update(() => ({ AAPL: "산 이유" }));
    show();
    expect(text()).toBeUndefined();
    on("2027-01-05");
    show();
    expect(text()).toContain("아직 파일로 내보낸 적이 없습니다.");

    fireEvent.click(screen.getByRole("button", { name: "지금 내보내기" }));
    expect(saveFile).toHaveBeenCalledWith(expect.any(Blob), "chartline-2027-01-05.json");
    expect(text()).toBe("파일로 내보냈습니다. 내려받은 파일을 잘 보관하세요.");
    expect(document.activeElement).toBe(screen.getByRole("status"));
    expect(document.body.textContent).toContain("마지막으로 내보낸 날은 2027-01-05 입니다.");

    on("2027-02-08");
    show();
    expect(text()).toBeUndefined(); // 바뀐 것이 없다
    act(() => notes.update(() => ({ AAPL: "다른 이유" })));
    expect(text()).toContain("마지막으로 내보낸 지 34일 지났고, 그 뒤 바뀐 것이 있습니다.");
  });

  it("화면을 켜 둔 채 날이 바뀌면 알리고, 나중에는 누른 날부터 센다", () => {
    vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] });
    on("2026-12-29");
    notes.update(() => ({ AAPL: "산 이유" }));
    show();
    on("2027-01-05");
    act(() => vi.advanceTimersByTime(60_000));
    expect(text()).toContain("아직 파일로");
    on("2027-01-12"); // 화면이 아직 새 날을 모른다
    fireEvent.click(screen.getByRole("button", { name: "나중에" }));
    expect(text()).toBe("7일 뒤에 다시 알립니다.");
    expect(backupState.current().value?.remindFrom).toBe("2027-01-19");
  });

  it("나중에를 누르면 7일 동안 알리지 않는다", () => {
    notes.update(() => ({ AAPL: "산 이유" }));
    backupState.update(() => ({ exported: null, digest: "", remindFrom: "2026-12-29" }));
    show();
    fireEvent.click(screen.getByRole("button", { name: "나중에" }));
    expect(text()).toBe("7일 뒤에 다시 알립니다.");
    on("2027-01-04");
    show();
    expect(text()).toBeUndefined();
    on("2027-01-05");
    show();
    expect(text()).toContain("아직 파일로");
    expect(saveFile).not.toHaveBeenCalled();
  });

  it("계정과 맞추고 있으면 알리지 않고, 끊겼으면 알린다", () => {
    notes.update(() => ({ AAPL: "산 이유" }));
    backupState.update(() => ({ exported: null, digest: "", remindFrom: "2026-12-29" }));
    copyOwner.update(() => "me");
    notes.update(() => ({ AAPL: "산 이유" }));
    show();
    expect(text()).toBeUndefined();
    act(() => accountStatus.set({ syncing: false }));
    expect(text()).toContain("계정에 저장하지 못한 채");
    act(() => copyOwner.update(() => null));
    expect(text()).toContain("아직 파일로");
  });
});
