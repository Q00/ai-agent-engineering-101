// The mini app's service worker. It only shows the agent's alerts as system notifications (Android Chrome needs a
// service worker for that) and brings the app forward when one is tapped. It has no fetch handler: nothing is
// cached, so every request still goes to the kit and a changed page is live on the next load.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
self.addEventListener('notificationclick', event => {
  event.notification.close();
  event.waitUntil((async () => {
    const open = await self.clients.matchAll({type: 'window', includeUncontrolled: true});
    for (const c of open) {
      if ('focus' in c) return c.focus();
    }
    if (self.clients.openWindow) return self.clients.openWindow('/');
  })());
});
