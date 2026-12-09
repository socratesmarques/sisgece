// Sem cache de páginas, formulários ou APIs com dados pessoais.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", event => event.waitUntil(self.clients.claim()));
self.addEventListener("push", event => {
  let tag = "sisgece", unread = 0;
  try {
    const data = event.data?.json();
    if (Number.isSafeInteger(data?.unread) && data.unread > 0) unread = data.unread;
    if (/^sisgece-\d+$/.test(data?.tag)) tag = data.tag;
  } catch {}
  event.waitUntil(Promise.all([self.registration.showNotification("SISGESE", {
    body: "Há uma nova atualização. Abra o painel da equipe para consultar.",
    tag,
    icon: "/static/img/sisgece-icone.svg"
  }), unread && self.navigator.setAppBadge ? self.navigator.setAppBadge(unread).catch(() => {}) : Promise.resolve()]));
});
self.addEventListener("notificationclick", event => {
  event.notification.close();
  event.waitUntil((async () => {
    const target = new URL("/equipe#notificacoes", self.location.origin).href;
    const clients = await self.clients.matchAll({type:"window", includeUncontrolled:true});
    const existing = clients.find(client => new URL(client.url).pathname === "/equipe");
    if (existing) {
      await existing.navigate(target);
      return existing.focus();
    }
    return self.clients.openWindow(target);
  })());
});
