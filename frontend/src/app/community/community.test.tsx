// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { Component, type ReactNode } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { PostForm } from "./post-form";
import { PostList } from "./post-list";
import { PostView } from "./post-view";
import { SymbolPosts } from "./symbol-posts";

const nav = vi.hoisted(() => ({ search: "", push: vi.fn(), replace: vi.fn() }));
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(nav.search),
  useRouter: () => nav,
  notFound: () => {
    throw new Error("NOT_FOUND");
  },
}));

const USER = { id: "8d1c3a52-0000-4000-8000-000000000001", nickname: "곰" };
const POST = {
  id: 7,
  title: "<img src=x onerror=alert(1)>",
  symbol: "AAPL",
  author: { nickname: "곰", hues: [10, 200] },
  created_at: "2027-01-01T00:00:00Z",
  likes: 1,
  dislikes: 0,
  comments: 1,
  views: 1234,
};
const DETAIL = {
  id: 7,
  state: "visible",
  post: POST,
  body: "첫 줄\n<b>둘째</b> https://a.com",
  my_vote: 0,
  mine: false,
  can_delete: false,
};
const COMMENT = {
  id: 1,
  author: { nickname: "새", hues: [1, 2] },
  body: "댓글입니다",
  created_at: "2027-01-01T00:00:00Z",
  mine: false,
  can_delete: false,
};

type Answer = { status?: number; body?: unknown };
let answers: Record<string, Answer>;
let sent: { method: string; path: string; body: unknown }[];

beforeEach(() => {
  nav.search = "id=7";
  sent = [];
  answers = {
    "GET /api/community": { body: { enabled: true, writable: true } },
    "GET /api/auth/me": { body: { login_enabled: true, user: USER } },
    "GET /api/community/posts": { body: { items: [POST], next_cursor: null } },
    "GET /api/community/posts/7": { body: DETAIL },
    "GET /api/community/posts/7/comments": { body: { items: [COMMENT], next_after: null } },
  };
  // jsdom 에는 없다
  HTMLDialogElement.prototype.showModal = vi.fn();
  HTMLDialogElement.prototype.close = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string | URL, init: RequestInit = {}) => {
      const method = init.method ?? "GET";
      const { pathname } = new URL(url, "http://x");
      if (method !== "GET")
        sent.push({
          method,
          path: pathname,
          body: init.body ? JSON.parse(init.body as string) : undefined,
        });
      const { status = 200, body } = answers[`${method} ${pathname}`] ?? { status: 204 };
      return new Response(status === 204 ? null : JSON.stringify(body), { status });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

class Boundary extends Component<{ children: ReactNode }> {
  override state = { message: "" };
  static getDerivedStateFromError = (error: Error) => ({ message: error.message });
  override render = () => this.state.message || this.props.children;
}
const show = (view: ReactNode) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const { container } = render(
    <QueryClientProvider client={client}>
      <Boundary>{view}</Boundary>
    </QueryClientProvider>,
  );
  return { client, container };
};
/** 다른 탭에서 로그인이 바뀐 뒤 돌아왔다 */
const become = async (client: QueryClient, user: typeof USER | null) => {
  answers["GET /api/auth/me"] = { body: { login_enabled: true, user } };
  await act(() => client.refetchQueries({ queryKey: ["me"] }));
};
const writes = () => sent.filter(({ path }) => !path.endsWith("/view"));

it("남이 쓴 것은 글자로만 보이고 https 주소만 링크가 된다", async () => {
  const { container } = show(<PostView />);

  await screen.findByRole("heading", { name: POST.title });
  expect(container.querySelector("img[src=x], article b")).toBeNull();
  const link = screen.getByRole("link", { name: "https://a.com" });
  expect(link.getAttribute("rel")).toBe("nofollow ugc noopener noreferrer");
  await waitFor(() => expect(sent.filter(({ path }) => path.endsWith("/view"))).toHaveLength(1));
});

it("좋아요를 누르고 다시 누르면 취소한다", async () => {
  answers["PUT /api/community/posts/7/vote"] = { body: { likes: 2, dislikes: 0, my_vote: 1 } };
  show(<PostView />);

  const like = await screen.findByRole("button", { name: "좋아요 1", pressed: false });
  await waitFor(() => expect(like.hasAttribute("disabled")).toBe(false)); // 누가 로그인했는지 안 뒤
  fireEvent.click(like);
  const pressed = await screen.findByRole("button", { name: "좋아요 2", pressed: true });
  await waitFor(() => expect(pressed.getAttribute("aria-disabled")).toBe("false"));
  fireEvent.click(pressed);

  await waitFor(() =>
    expect(writes().map(({ body }) => body)).toEqual([
      { user_id: USER.id, value: 1 },
      { user_id: USER.id, value: 0 },
    ]),
  );
});

it("로그인하지 않으면 읽기만 한다", async () => {
  answers["GET /api/auth/me"] = { body: { login_enabled: true, user: null } };
  show(<PostView />);

  await screen.findByText("댓글입니다");
  expect((await screen.findByRole("link", { name: "로그인" })).getAttribute("href")).toContain(
    "/api/auth/login",
  );
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "좋아요 1" }).disabled).toBe(true);
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button", { name: "신고" })).toBeNull();
});

it("댓글을 쓰지 못하면 까닭을 알리고 적은 것을 남긴다", async () => {
  answers["POST /api/community/posts/7/comments"] = { status: 403, body: { detail: "too_new" } };
  show(<PostView />);

  const box = await screen.findByRole<HTMLTextAreaElement>("textbox", { name: "댓글" });
  fireEvent.change(box, { target: { value: "안녕" } });
  fireEvent.click(screen.getByRole("button", { name: "댓글 쓰기" }));

  expect((await screen.findByRole("alert")).textContent).toContain("10분");
  expect(box.value).toBe("안녕");
  expect(writes()[0]!.body).toEqual({ user_id: USER.id, body: "안녕" });
});

it("까닭을 골라 신고한다", async () => {
  show(<PostView />);

  const article = within(await screen.findByRole("article"));
  fireEvent.click(await article.findByRole("button", { name: "신고" }));
  fireEvent.click(article.getByLabelText(/매수 권유/));
  fireEvent.click(
    within(article.getByRole("dialog", { hidden: true })).getByRole("button", {
      name: "신고",
      hidden: true,
    }),
  );

  await screen.findByText("신고했습니다.");
  expect(writes()).toEqual([
    {
      method: "POST",
      path: "/api/community/posts/7/reports",
      body: { user_id: USER.id, reason: "manipulation" },
    },
  ]);
});

it("지운 글은 댓글만 보이고 새 댓글을 받지 않는다", async () => {
  answers["GET /api/community/posts/7"] = {
    body: { ...DETAIL, state: "deleted", post: null, body: "" },
  };
  show(<PostView />);

  await screen.findByRole("heading", { name: "지운 글입니다" });
  await screen.findByText("댓글입니다");
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(sent).toEqual([]);
});

it.each(["", "id=abc", "id=-1", "id=1/../2"])("틀린 주소는 없는 화면이다: %s", (search) => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  nav.search = search;
  show(<PostView />);
  expect(screen.getByText("NOT_FOUND")).toBeDefined();
});

it("커뮤니티를 끈 서버에서는 없는 화면이고 글을 부르지 않는다", async () => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  answers["GET /api/community"] = { body: { enabled: false, writable: false } };
  show(<PostList />);
  await screen.findByText("NOT_FOUND");
  cleanup();
  show(<SymbolPosts code="AAPL" />);
  await waitFor(() => expect(vi.mocked(fetch)).toHaveBeenCalled());
  expect(
    vi.mocked(fetch).mock.calls.filter(([url]) => String(url).includes("/posts")),
  ).toHaveLength(0);
});

it("목록에서 종목과 정렬을 주소로 고른다", async () => {
  nav.search = "code=aapl&sort=likes";
  show(<PostList />);

  await screen.findByRole("link", { name: POST.title });
  const asked = vi.mocked(fetch).mock.calls.map(([url]) => new URL(String(url), "http://x"));
  const { searchParams } = asked.find(({ pathname }) => pathname.endsWith("/posts"))!;
  expect(Object.fromEntries(searchParams)).toEqual({ sort: "likes", symbol: "AAPL" });
  expect(screen.getByRole("link", { name: "좋아요" }).getAttribute("aria-current")).toBe("true");
  expect((await screen.findByRole("link", { name: "글쓰기" })).getAttribute("href")).toBe(
    "/community/write?code=AAPL",
  );
});

it("글을 올리면 그 글로 간다. 너무 길면 올리지 못한다", async () => {
  nav.search = "code=AAPL";
  answers["POST /api/community/posts"] = { status: 201, body: { id: 9 } };
  show(<PostForm />);

  const title = await screen.findByRole("textbox", { name: "제목" });
  const submit = screen.getByRole<HTMLButtonElement>("button", { name: "올리기" });
  fireEvent.change(screen.getByRole("textbox", { name: "내용" }), { target: { value: "글" } });
  fireEvent.change(title, { target: { value: "가".repeat(101) } });
  expect(submit.disabled).toBe(true);
  fireEvent.change(title, { target: { value: "제목" } });
  fireEvent.click(submit);

  await waitFor(() => expect(nav.replace).toHaveBeenCalledWith("/community/post?id=9"));
  expect(writes()[0]!.body).toEqual({
    user_id: USER.id,
    title: "제목",
    body: "글",
    symbol: "AAPL",
  });
});

it("차트 옆에는 그 종목의 글이 있을 때만 보인다", async () => {
  const { container } = show(<SymbolPosts code="AAPL" />);
  await screen.findByRole("link", { name: POST.title });
  expect(screen.getByRole("link", { name: "모두 보기" }).getAttribute("href")).toBe(
    "/community?code=AAPL",
  );
  cleanup();

  answers["GET /api/community/posts"] = { body: { items: [], next_cursor: null } };
  show(<SymbolPosts code="AAPL" />);
  await waitFor(() => expect(vi.mocked(fetch).mock.calls.length).toBe(4));
  expect(container.textContent).toBe("");
});

const OTHER = { id: "8d1c3a52-0000-4000-8000-000000000002", nickname: "새" };
const draft = async () => {
  const box = await screen.findByRole<HTMLTextAreaElement>("textbox", { name: "댓글" });
  fireEvent.change(box, { target: { value: "적던 글" } });
};
const typed = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "댓글" }).value;

it("로그인이 끝나도 적던 글은 남고, 다시 로그인하면 이어서 올린다", async () => {
  answers["POST /api/community/posts/7/comments"] = { status: 401 };
  const { client } = show(<PostView />);
  await draft();

  await become(client, null);
  fireEvent.click(screen.getByRole("button", { name: "댓글 쓰기" }));
  expect((await screen.findByRole("alert")).textContent).toContain("새 탭에서 로그인");
  expect(typed()).toBe("적던 글");

  await become(client, USER);
  expect(typed()).toBe("적던 글");
});

it("다른 사람으로 바뀌면 적던 글을 넘기지 않고 글을 다시 받는다", async () => {
  const { client } = show(<PostView />);
  await draft();
  answers["GET /api/community/posts/7"] = { body: { ...DETAIL, mine: true } };

  await become(client, OTHER);

  await waitFor(() => expect(typed()).toBe(""));
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "좋아요 1" }).getAttribute("title")).toContain(
      "자기 글",
    ),
  );
});

it("더 불러오지 못하면 알리고, 겹쳐 온 글은 한 번만 보인다", async () => {
  nav.search = "sort=likes";
  const first = { items: [POST], next_cursor: "1.7" };
  answers["GET /api/community/posts"] = { body: first };
  show(<PostList />);
  const more = await screen.findByRole("button", { name: "더 보기" });

  answers["GET /api/community/posts"] = { status: 503 };
  fireEvent.click(more);
  expect((await screen.findByRole("alert")).textContent).toContain("더 불러오지 못했습니다");

  answers["GET /api/community/posts"] = {
    body: { items: [POST, { ...POST, id: 3, title: "다음" }], next_cursor: null },
  };
  fireEvent.click(screen.getByRole("button", { name: "더 보기" }));
  await screen.findByRole("link", { name: "다음" });
  expect(screen.getAllByRole("link", { name: POST.title })).toHaveLength(1);
});

it("글을 적는 중에는 붙인 종목이 화면을 떠나는 링크가 아니다", async () => {
  nav.search = "code=AAPL";
  show(<PostForm />);
  await screen.findByRole("textbox", { name: "제목" });
  expect(screen.queryByRole("link", { name: /AAPL/ })).toBeNull();
});

it("신고로 가려진 내 댓글도 지울 수 있다", async () => {
  const hidden = { ...COMMENT, author: null, body: null, mine: true, can_delete: true };
  answers["GET /api/community/posts/7/comments"] = { body: { items: [hidden], next_after: null } };
  show(<PostView />);

  const comments = within(await screen.findByRole("region", { name: "댓글" }));
  await comments.findByText("신고로 가린 댓글입니다.");
  expect(await comments.findByRole("button", { name: "지우기" })).toBeDefined();
});
