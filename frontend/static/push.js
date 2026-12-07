(() => {
  const section = document.getElementById("notificacoes");
  const supported = window.isSecureContext && "serviceWorker" in navigator &&
    "PushManager" in window && "Notification" in window;
  if (window.isSecureContext && "serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  const announcement = document.getElementById("push-announcement");
  if (announcement) announcement.addEventListener("submit", async event => {
    event.preventDefault();
    if (!window.confirm("Enviar comunicado geral aos dispositivos inscritos?")) return;
    const submit = announcement.querySelector("button");
    const feedback = document.getElementById("push-announcement-status");
    submit.disabled = true;
    try {
      await api("push/announcement", {message: announcement.elements.message.value}, confirmsWrite);
      announcement.reset();
      feedback.textContent = "Comunicado colocado na fila de envio.";
    } catch (error) {
      feedback.textContent = error.message;
    } finally { submit.disabled = false; }
  });
  if (!section) return;
  const status = document.getElementById("push-status");
  const activate = document.getElementById("push-enable");
  const deactivate = document.getElementById("push-disable");
  const read = document.getElementById("push-read");
  const list = document.getElementById("push-list");
  let config, busy = false;
  const report = text => { status.textContent = text; };
  const keyBytes = key => Uint8Array.from(atob(key.replace(/-/g, "+").replace(/_/g, "/")
    .padEnd(Math.ceil(key.length / 4) * 4, "=")), c => c.charCodeAt(0));
  async function refresh() {
    const inbox = await api("push/inbox");
    activate.hidden = !supported || !config?.enabled || inbox.active;
    deactivate.hidden = !inbox.active;
    read.hidden = !inbox.unread;
    list.replaceChildren();
    for (const item of inbox.items) {
      const li = document.createElement("li");
      li.textContent = (item.lido ? "" : "Nova · ") + item.texto + " — " +
        new Date(item.criado_em).toLocaleString("pt-BR");
      list.append(li);
    }
    report(inbox.active ? "Notificações ativas neste dispositivo. " + inbox.unread + " não lidas." :
      !config?.enabled ? "Notificações ainda não habilitadas pelo SISGECE." :
      supported ? "Ative antes de enviar sua próxima solicitação." :
      "No iPhone, adicione o site à Tela de Início e abra o aplicativo. Use um navegador compatível.");
    if (inbox.unread && navigator.setAppBadge) navigator.setAppBadge(inbox.unread).catch(() => {});
    else if (navigator.clearAppBadge) navigator.clearAppBadge().catch(() => {});
  }
  async function operate(fn) {
    if (busy) return;
    busy = true;
    activate.disabled = deactivate.disabled = read.disabled = true;
    try { await fn(); await refresh(); }
    catch (error) { report(error.message || "Não foi possível concluir a operação."); }
    finally { busy = false; activate.disabled = deactivate.disabled = read.disabled = false; }
  }
  activate.onclick = () => operate(async () => {
    if (!supported || !config?.enabled) return;
    // Pedido de permissão no próprio gesto do usuário (também no iOS).
    if (await Notification.requestPermission() !== "granted") {
      throw Error("Permissão não concedida. Verifique os ajustes do dispositivo.");
    }
    await navigator.serviceWorker.register("/sw.js");
    const reg = await navigator.serviceWorker.ready;
    let sub = await reg.pushManager.getSubscription();
    if (!sub) sub = await reg.pushManager.subscribe({
      userVisibleOnly: true, applicationServerKey: keyBytes(config.key)
    });
    try {
      await api("push/subscribe", {subscription: sub.toJSON()}, confirmsWrite);
    } catch (error) {
      // Uma inscrição antiga sem o cookie não permite recuperar o histórico.
      if (error.status === 409) {
        await sub.unsubscribe();
        throw Error("Inscrição anterior encontrada. Ative novamente para criar uma nova inscrição.");
      }
      throw error;
    }
  });
  deactivate.onclick = () => operate(async () => {
    await api("push/unsubscribe", {}, confirmsWrite);
    if (supported) {
      const reg = await navigator.serviceWorker.getRegistration();
      const sub = await reg?.pushManager.getSubscription();
      if (sub) await sub.unsubscribe();
    }
    if (navigator.clearAppBadge) await navigator.clearAppBadge().catch(() => {});
  });
  read.onclick = () => operate(() => api("push/read", {}, confirmsWrite));
  async function init() {
    try { config = await api("push/config"); await refresh(); }
    catch (error) { report(error.message); }
  }
  init();
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && !busy && config) refresh().catch(() => {});
  });
  window.addEventListener("sisgece:submitted", () => { if (config) refresh().catch(() => {}); });
})();
