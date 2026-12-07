// Sem cache de páginas, formulários ou APIs com dados pessoais.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", event => event.waitUntil(self.clients.claim()));
self.addEventListener("push", event => {
  let tag = "sisgece";
  try {
    const data = event.data?.json();
    if (/^sisgece-\d+$/.test(data?.tag)) tag = data.tag;
  } catch {}
  event.waitUntil(self.registration.showNotification("SISGECE", {
    body: "Há uma nova atualização. Abra o aplicativo para consultar.",
    tag,
    icon: "/static/img/sisgece-icone.svg"
  }));
});
self.addEventListener("notificationclick", event => {
  event.notification.close();
  event.waitUntil((async () => {
    const target = new URL("/#notificacoes", self.location.origin).href;
    const clients = await self.clients.matchAll({type:"window", includeUncontrolled:true});
    const existing = clients.find(client => new URL(client.url).pathname === "/");
    if (existing) {
      await existing.navigate(target);
      return existing.focus();
    }
    return self.clients.openWindow(target);
  })());
});
