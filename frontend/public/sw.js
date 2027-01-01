// 앱을 꺼도 오는 가격 알림(ADR 0053). 화면을 저장해 두는 일은 하지 않는다
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("push", (event) => {
  const { title = "내 가격 도달", body = "", code = "" } = event.data?.json() ?? {};
  event.waitUntil(
    self.registration.showNotification(title, { body, icon: "/icon-192.png", data: { code } }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const { code } = event.notification.data;
  const url = new URL(code ? `/chart?code=${encodeURIComponent(code)}` : "/", self.location.origin);
  event.waitUntil(
    (async () => {
      const [open] = await self.clients.matchAll({ type: "window" });
      try {
        await open.focus();
        await open.navigate(url);
      } catch {
        await self.clients.openWindow(url); // 열린 창이 없거나 옮기지 못했다
      }
    })(),
  );
});
