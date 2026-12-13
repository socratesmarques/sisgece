(() => {
  const section = $("notificacoes");
  if (!section) return;
  const supported = window.isSecureContext && "serviceWorker" in navigator &&
    "PushManager" in window && "Notification" in window;
  const status = $("push-status"), activate = $("push-enable"), deactivate = $("push-disable"),
    test = $("push-test"), read = $("push-read"), list = $("push-list"), count = $("push-count"),
    delivery = $("push-delivery");
  let config, registration, busy = false, loading = false;
  const cursors = [null];
  const navigation = node(section, "div");
  navigation.className = "push-actions";
  const recent = node(navigation, "button", "Mais recentes");
  const older = node(navigation, "button", "Mais antigos");
  recent.hidden = older.hidden = true;
  const help = node(section, "details");
  node(help, "summary", "Instalação e diagnóstico");
  const check = node(help, "p");
  node(help, "p", "No iPhone, abra a área da equipe no Safari, toque em Compartilhar e depois em Adicionar à Tela de Início. Abra o ícone criado para ativar os avisos.");
  node(help, "p", "No Android, use a opção de instalar ou adicionar à tela inicial no menu do navegador. Confira também as permissões do sistema e o modo Não Perturbe.");
  let rendered = "";
  const report = text => { status.textContent = text; };
  const keyBytes = key => Uint8Array.from(atob(key.replace(/-/g, "+").replace(/_/g, "/")
    .padEnd(Math.ceil(key.length / 4) * 4, "=")), c => c.charCodeAt(0));
  async function refresh() {
    const cursor = cursors.at(-1);
    const inbox = await api("push/inbox" + (cursor ? "?antes=" + cursor : ""));
    const sub = supported && registration ? await registration.pushManager.getSubscription().catch(() => null) : null;
    const active = inbox.active && !!sub && Notification.permission === "granted";
    activate.hidden = !supported || !config?.enabled || active || Notification.permission === "denied";
    deactivate.hidden = !inbox.active && !sub;
    test.hidden = !active;
    read.hidden = !inbox.unread;
    count.hidden = !inbox.unread;
    count.textContent = inbox.unread > 99 ? "99+" : String(inbox.unread);
    check.textContent = [
      matchMedia("(display-mode: standalone)").matches || navigator.standalone ? "Modo instalado" : "Modo navegador",
      registration?.active ? "Serviço registrado" : "Serviço não registrado",
      "Atualizado às " + new Date().toLocaleTimeString("pt-BR")
    ].join(" · ");
    const signature = JSON.stringify(inbox.items);
    if (signature !== rendered) {
      rendered = signature;
      const focusedId = list.contains(document.activeElement) && document.activeElement.dataset.notice;
      list.replaceChildren();
      for (const item of inbox.items) {
        const li = node(list, "li", (item.lido ? "" : "Nova · ") + item.texto);
        li.dataset.unread = String(!item.lido);
        node(li, "small", new Date(item.criado_em).toLocaleString("pt-BR", {timeZone:"America/Fortaleza"}));
        li.tabIndex = -1;
        if (!item.lido) {
          const mark = node(li, "button", "Marcar como lida");
          mark.dataset.notice = item.id;
          mark.onclick = () => operate(() => api("push/read", {id:item.id}, confirmsWrite));
        }
        if (focusedId === String(item.id)) (li.querySelector("button") || li).focus({preventScroll:true});
      }
      if (!inbox.items.length) node(list, "li", "Nenhum aviso nesta página nos últimos 30 dias.");
    }
    recent.hidden = !cursor;
    older.hidden = !inbox.more;
    recent.onclick = () => changePage(null);
    older.onclick = () => changePage(inbox.items.at(-1)?.id);
    report(active ? "Notificações ativas neste dispositivo." :
      !window.isSecureContext ? "Abra o painel por HTTPS para ativar as notificações." :
      !config?.enabled ? "Envio ao dispositivo indisponível. A central continua funcionando." :
      supported && Notification.permission === "denied" ? "Notificações bloqueadas. Revise as permissões do site no dispositivo." :
      supported ? "Ative para receber avisos mesmo com o painel fechado." :
      "Use um navegador compatível. No iPhone, abra o painel instalado na Tela de Início.");
    delivery.textContent = inbox.last ? ({
      sent: "Último envio aceito pelo serviço de push (não confirma exibição).",
      pending: "Último envio aguardando processamento.",
      failed: "Último envio falhou. Consulte o suporte."
    }[inbox.last.estado] || "") + " Tentativas registradas: " + inbox.last.tentativas + "." : "";
    if (inbox.unread && navigator.setAppBadge) navigator.setAppBadge(inbox.unread).catch(() => {});
    else if (navigator.clearAppBadge) navigator.clearAppBadge().catch(() => {});
  }
  async function changePage(cursor) {
    if (busy || loading) return;
    busy = true;
    const previous = cursor ? cursors.push(cursor) : cursors.pop();
    try {
      await refresh();
      list.firstElementChild?.focus();
    } catch (error) {
      if (cursor) cursors.pop();
      else cursors.push(previous);
      report(error.message);
    } finally { busy = false; }
  }
  async function operate(fn) {
    if (busy || loading) return;
    busy = true;
    activate.disabled = deactivate.disabled = test.disabled = read.disabled = true;
    try { await fn(); await refresh(); }
    catch (error) { report(error.message || "Não foi possível concluir a operação."); }
    finally { busy = false; activate.disabled = deactivate.disabled = test.disabled = read.disabled = false; }
  }
  activate.onclick = () => operate(async () => {
    if (!supported || !config?.enabled) return;
    if (await Notification.requestPermission() !== "granted")
      throw Error("Permissão não concedida. Verifique os ajustes do dispositivo.");
    await navigator.serviceWorker.register("/sw.js");
    registration = await navigator.serviceWorker.ready;
    let sub = await registration.pushManager.getSubscription();
    if (!sub) sub = await registration.pushManager.subscribe({
      userVisibleOnly: true, applicationServerKey: keyBytes(config.key)
    });
    try {
      await api("push/subscribe", {subscription: sub.toJSON()}, confirmsWrite);
    } catch (error) {
      if (error.status === 409) {
        await sub.unsubscribe();
        throw Error("Inscrição anterior removida do navegador. Clique em ativar novamente.");
      }
      throw error;
    }
    const inbox = await api("push/inbox");
    if (!inbox.active) throw Error("O servidor não reconheceu este dispositivo. Confira os cookies e tente novamente.");
  });
  deactivate.onclick = () => operate(async () => {
    await api("push/unsubscribe", {}, confirmsWrite);
    const sub = await registration?.pushManager.getSubscription();
    if (sub) await sub.unsubscribe();
    if (navigator.clearAppBadge) await navigator.clearAppBadge().catch(() => {});
  });
  read.onclick = () => operate(() => api("push/read", {}, confirmsWrite));
  test.onclick = () => operate(() => api("push/test", {}, confirmsWrite));
  async function update() {
    if (!user || busy || loading) return;
    loading = true;
    const controls = section.querySelectorAll("button:enabled");
    controls.forEach(button => button.disabled = true);
    try { await refresh(); }
    catch (error) {
      if (error.status === 401) { count.hidden = true; list.replaceChildren(); rendered = ""; }
      report(error.message);
    } finally {
      loading = false;
      controls.forEach(button => button.disabled = false);
    }
  }
  window.addEventListener("sisgece:staff-ready", async () => {
    try {
      config = await api("push/config");
      if (supported && config.enabled) {
        registration = await navigator.serviceWorker.register("/sw.js");
      }
      await update();
    } catch (error) { await update(); report("Central disponível sem ativação do dispositivo. " + error.message); }
  });
  window.addEventListener("sisgece:push-open", update);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) update(); });
  setInterval(() => { if (!document.hidden) update(); }, 15000);
})();
