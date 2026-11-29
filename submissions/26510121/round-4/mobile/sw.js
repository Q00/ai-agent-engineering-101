self.addEventListener("push", event => {
  let notice = {};
  try {
    if (event.data) notice = event.data.json();
  } catch {
    // WebKit requires a visible notification for every received push.
  }
  event.waitUntil(self.registration.showNotification(notice.title || "seochanit 상점", {
    body: notice.body || "상점에 새 알림이 있습니다.",
    tag: notice.id || "seochanit",
    icon: "/apple-touch-icon.png"
  }));
});

self.addEventListener("notificationclick", event => {
  event.notification.close();
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({type: "window", includeUncontrolled: true});
    const app = windows.find(window => new URL(window.url).origin === self.location.origin);
    if (app) await app.focus();
    else await self.clients.openWindow("/");
  })());
});
