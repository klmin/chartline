// 앱을 꺼도 오는 가격과 일정 알림(ADR 0053, 0061). 화면을 저장해 두는 일은 하지 않는다
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("push", (event) => {
  const {
    title = "내 가격 도달",
    body = "",
    code = "",
    path = "",
    tag = "",
  } = event.data?.json() ?? {};
  event.waitUntil(
    self.registration.showNotification(title, {
      body,
      icon: "/icon-192.png",
      data: { code, path },
      tag, // 화면이 먼저 띄웠으면 그것을 바꾼다(lib/price-alerts.ts)
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const { code, path } = event.notification.data;
  const chart = code ? `/chart?code=${encodeURIComponent(code)}` : "/";
  const url = new URL(path || chart, self.location.origin);
  event.waitUntil(
    (async () => {
      // 다른 화면은 옮기지 않는다. 쓰던 글이 사라질 수 있다
      const windows = await self.clients.matchAll({ type: "window" });
      const open = windows.find((window) => window.url === url.href);
      await (open ? open.focus() : self.clients.openWindow(url));
    })(),
  );
});
