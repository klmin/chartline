// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { sendVisit } from "@/lib/visits";

import { VisitSignal } from "./visit-signal";

const page = vi.hoisted(() => ({ path: "/", query: "" }));
vi.mock("next/navigation", () => ({
  usePathname: () => page.path,
  useSearchParams: () => new URLSearchParams(page.query),
}));
vi.mock("@/lib/visits", () => ({ sendVisit: vi.fn() }));

afterEach(cleanup);

it("화면과 종목이 바뀔 때마다 한 번씩 알리고 관리자 화면과 스스로 알리는 종목 화면은 알리지 않는다", () => {
  const { rerender } = render(<VisitSignal />);
  const go = (path: string, query = "") => {
    Object.assign(page, { path, query });
    rerender(<VisitSignal />);
  };
  go("/chart", "code=AAPL");
  go("/chart", "code=AAPL&x=1");
  go("/chart", "code=MSFT");
  go("/compare", "codes=A,B&code=C");
  go("/admin");
  go("/stocks/AAPL");
  go("/stocks");
  expect(vi.mocked(sendVisit).mock.calls).toEqual([
    ["/", null],
    ["/chart", "AAPL"],
    ["/chart", "MSFT"],
    ["/compare", null],
    ["/stocks", null],
  ]);
});
