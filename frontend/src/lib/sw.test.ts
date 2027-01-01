import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

import { expect, it } from "vitest";

type Handler = (event: object) => void;

it.each([
  [{ title: "일정", path: "/calendar" }, "/calendar"],
  [{ title: "가격", code: "005930.KS" }, "/chart?code=005930.KS"],
  [{ title: "모름" }, "/"],
])("%j 를 누르면 %s 로 간다", async (message, path) => {
  const handlers: Record<string, Handler> = {};
  const opened: string[] = [];
  let data: unknown;
  const self = {
    addEventListener: (name: string, handler: Handler) => (handlers[name] = handler),
    location: { origin: "https://x" },
    registration: {
      showNotification: async (_: string, options: { data: unknown }) => (data = options.data),
    },
    clients: {
      matchAll: async () => [],
      openWindow: async (url: URL | string) => opened.push(String(url)),
    },
  };
  runInNewContext(readFileSync("public/sw.js", "utf8"), { self, clients: self.clients, URL });
  const run = async (name: string, event: object) => {
    let work: unknown;
    handlers[name]!({ ...event, waitUntil: (promise: unknown) => (work = promise) });
    await work;
  };
  await run("push", { data: { json: () => message } });
  await run("notificationclick", { notification: { data, close: () => {} } });
  expect(opened).toEqual([`https://x${path}`]);
});
