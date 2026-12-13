if ($("login")) {
  bind("login", async (body) => {
    await api("login", body, confirmsWrite);
    location.reload();
  });
  $("sair").onclick = () =>
    run(async () => {
      await api("logout", {}, confirmsWrite);
      try {
        const registration = await navigator.serviceWorker?.getRegistration();
        const subscription = await registration?.pushManager.getSubscription();
        if (subscription) await subscription.unsubscribe();
      } catch {}
      location.reload();
    });
  bind("filtro", async () => {
    await list();
    $("detalhe").hidden = true;
  });
  $("filtro").onreset = () => {
    queueMicrotask(() => run(async () => {
      await list();
      $("detalhe").hidden = true;
    }));
  };
  const announcement = $("push-announcement");
  if (announcement) announcement.addEventListener("submit", async event => {
    event.preventDefault();
    if (user?.perfil !== "superusuário" || !window.confirm("Enviar comunicado geral aos dispositivos inscritos?")) return;
    const submit = announcement.querySelector("button");
    const feedback = $("push-announcement-status");
    submit.disabled = true;
    try {
      await api("push/announcement", {message: announcement.elements.message.value}, confirmsWrite);
      announcement.reset();
      feedback.textContent = "Comunicado colocado na fila de envio.";
    } catch (error) {
      feedback.textContent = error.message;
    } finally { submit.disabled = false; }
  });
  const sections = {pedidos:"area-pedidos",historico:"historico-pedidos",equipe:"admin",mensagens:"mensagens-painel",notificacoes:"notificacoes"};
  // A navegação não deve bloquear enquanto uma busca de outra aba termina.
  for (const area of Object.keys(sections)) {
    $("ver-"+area).onclick = async () => {
      if ($("ver-mensagens").getAttribute("aria-pressed") === "true" &&
          area !== "mensagens" && messageIsDirty() &&
          !window.confirm("Descartar alterações não salvas da mensagem?")) return;
      for (const [key,id] of Object.entries(sections)) {
        $(id).hidden = key !== area;
        $("ver-"+key).setAttribute("aria-pressed", String(key === area));
      }
      try {
        if (area === "equipe") await accounts();
        if (area === "historico") await requestHistory();
        if (area === "mensagens") await loadMessageModels();
        if (area === "notificacoes") window.dispatchEvent(new Event("sisgece:push-open"));
      } catch (error) {
        $("aviso").textContent = error.message || "Não foi possível carregar a seção.";
        $("aviso").focus();
      }
    };
  }
  bind("buscar-historico", () => requestHistory());
  $("mensagens-form").onsubmit = e => {e.preventDefault(); run(saveMessageModel);};
  $("mensagens-restaurar").onclick = () => {
    if (window.confirm("Restaurar o texto original e reativar este aviso?")) run(restoreMessageModel);
  };
  $("mensagens-texto").addEventListener("input", () => {updateMessageDirty(); scheduleMessagePreview();});
  $("mensagens-ativo").onchange = updateMessageDirty;
  $("mensagens-movimentacao").onchange = scheduleMessagePreview;
  for (const control of document.querySelectorAll("[data-message-token]")) {
    control.onclick = () => insertMessageToken(control.dataset.messageToken);
  }
  $("adicionar").onclick = () => editAccount();
  $("cancelar").onclick = () => $("editor").close();
  $("conta").elements.perfil.onchange = roleHelp;
  bind("buscar-equipe", () => accounts());
  bind("filtro-contas", () => audit());
  document.querySelector(".audit-box").ontoggle = (e) => {
    if (e.target.open) run(() => audit());
  };
  bind("conta", async (body) => {
    const editing = Boolean(body.id);
    body.ativo = $("conta").elements.ativo.checked;
    if (editing) body.id = Number(body.id);
    else delete body.id;
    try {
      await api("contas", body, confirmsWrite);
    } catch (error) {
      $("erro-conta").textContent = error.message;
      return;
    }
    $("editor").close();
    if (body.id === user.id) { location.reload(); return; }
    await accounts();
    if (document.querySelector(".audit-box").open) await audit();
    $("aviso").textContent = editing ? "Alterações salvas." : "Funcionário adicionado.";
  });
  const loginButton = $("login").querySelector("button");
  loginButton.disabled = true;
  run(async () => {
    try {
      user = await api("me", undefined, (profile) =>
        Number.isInteger(profile.id) && typeof profile.perfil === "string" && typeof profile.nome === "string");
    } catch (error) {
      if (error.status === 401) return;
      throw error;
    }
    $("entrada").hidden = true;
    $("painel").hidden = false;
    $("perfil").textContent = "Painel de " + user.perfil + " · " + user.nome;
    $("areas").hidden = false;
    $("ver-equipe").hidden = user.perfil !== "superusuário";
    $("ver-mensagens").hidden = user.perfil !== "superusuário";
    window.dispatchEvent(new Event("sisgece:staff-ready"));
    if (location.hash === "#notificacoes") $("ver-notificacoes").click();
    await list();
  }).finally(() => { loginButton.disabled = false; });
}
let listPage = 1;
let lastOpened;
function localDate(date) {
  return date ? date.split("-").reverse().join("/") : "";
}
async function list(page = 1) {
  const p = new URLSearchParams(fields($("filtro")));
  p.set("pagina", page);
  const el = $("lista");
  const controls = [$("filtro").querySelector("button"), ...el.querySelectorAll("button")];
  for (const control of controls) control.disabled = true;
  el.setAttribute("aria-busy", "true");
  let r;
  try {
    r = await api("pedidos?" + p, undefined, (data) =>
      Array.isArray(data.itens) && typeof data.mais === "boolean" &&
      data.itens.every((item) => Number.isInteger(item?.id) &&
        typeof item.tipo === "string" && typeof item.protocolo === "string" &&
        typeof item.status === "string"));
  } finally {
    el.removeAttribute("aria-busy");
    for (const control of controls) control.disabled = false;
  }
  if (page > 1 && !r.itens.length) return list(page - 1);
  listPage = page;
  $("resumo-lista").textContent = r.itens.length
    ? "Página " + page + " · " + r.itens.length + (r.itens.length === 1 ? " registro" : " registros")
    : "Experimente ajustar os filtros.";
  el.replaceChildren();
  if (!r.itens.length) node(el, "p", "Nenhuma solicitação encontrada.");
  const canDelete = ["coordenação", "superusuário"].includes(user.perfil);
  for (const item of r.itens) {
    const line = node(el, "article");
    line.className = "record";
    const name = node(line, "div");
    node(name, "strong", item.aluno);
    node(name, "small", item.tipo + " · " + item.protocolo);
    if (item.data_solicitada) {
      node(name, "small", [localDate(item.data_solicitada), item.horario_solicitado?.slice(0,5)].filter(Boolean).join(" · "));
    }
    const status = node(
      line,
      "span",
      item.status === "APROVADA"
        ? [item.status, item.etapa].filter(Boolean).join(" · ")
        : item.status,
    );
    status.className = "badge";
    status.dataset.status = item.status;
    const actions = node(line, "div");
    actions.className = "record-actions";
    const open = button(actions, "Abrir detalhes", () => detail(item.id));
    open.dataset.sid = item.id;
    open.setAttribute("aria-controls", "detalhe");
    if (canDelete) {
      const remove = node(actions, "button");
      remove.type = "button";
      remove.className = "delete-request";
      remove.setAttribute("aria-label", "Excluir solicitação " + item.protocolo);
      remove.title = "Excluir solicitação";
      const icon = node(remove, "span");
      icon.className = "trash-icon";
      icon.setAttribute("aria-hidden", "true");
      remove.onclick = () => confirmDeletion(item, line, page);
    }
  }
  pager(el, page, r.mais, list);
}

function confirmDeletion(item, line, page) {
  if (pending) return;
  const dialog = $("excluir-pedido");
  const form = dialog.querySelector("form");
  const cancel = form.querySelector("[value=cancelar]");
  const confirm = $("confirmar-exclusao");
  const error = $("erro-exclusao");
  $("pedido-a-excluir").textContent = [item.aluno, item.protocolo].filter(Boolean).join(" · ");
  error.textContent = "";
  dialog.oncancel = (event) => {
    if (confirm.disabled) event.preventDefault();
  };
  form.onsubmit = (event) => {
    if (event.submitter !== confirm) return;
    event.preventDefault();
    run(async () => {
      cancel.disabled = confirm.disabled = true;
      confirm.textContent = "Excluindo…";
      error.textContent = "";
      try {
        await api("pedidos/" + item.id + "/excluir", {}, confirmsWrite);
      } catch (failure) {
        error.textContent = failure.status
          ? failure.message : "Não foi possível confirmar a exclusão. Tente novamente.";
        cancel.disabled = false;
        cancel.focus();
        return;
      } finally {
        cancel.disabled = confirm.disabled = false;
        confirm.textContent = "Confirmar exclusão";
      }
      window.dispatchEvent(new Event("sisgece:changed"));
      dialog.close();
      line.remove();
      const details = $("detalhe");
      if (details.dataset.requestId === String(item.id)) {
        details.hidden = true;
        details.replaceChildren();
        delete details.dataset.requestId;
      }
      try {
        await list(page);
      } catch {
        throw Error("Solicitação excluída, mas não foi possível atualizar a lista. Busque novamente.");
      }
      $("aviso").textContent = "Solicitação excluída.";
      $("aviso").focus();
    });
  };
  dialog.showModal();
}

async function detail(id, page = 1) {
  const el = $("detalhe");
  el.hidden = true;
  el.replaceChildren();
  const r = await api("pedidos/" + id + "?pagina=" + page, undefined, (data) =>
    typeof data.tipo === "string" && typeof data.status === "string" &&
    isRecord(data.confirmacoes) && Array.isArray(data.historico?.itens));
  lastOpened = id;
  const back = button(el, "Voltar à lista", () => {
    el.hidden = true;
    const previous = $("lista").querySelector('button[data-sid="' + lastOpened + '"]');
    (previous || $("filtro").elements.q).focus();
  });
  back.className = "secondary";
  node(el, "h2", "Solicitação " + r.protocolo);
  const labels = {
    aluno: "Estudante",
    matricula: "Matrícula",
    responsavel: "Responsável",
    cpf: "CPF",
    parentesco: "Parentesco",
    telefone: "Telefone",
    origem: "Solicitante",
  };
  const facts = node(el, "dl");
  facts.className = "facts";
  for (const [k, v] of Object.entries({
    ...r.declarado,
    tipo: r.tipo,
    data: localDate(r.data_solicitada),
    horário: r.horario_solicitado,
    justificativa: r.justificativa,
    situação: r.status,
    etapa: r.etapa,
    mensagem: r.mensagem,
  })) {
    if (v) {
      const field = node(facts, "div");
      node(field, "dt", labels[k] || k[0].toUpperCase() + k.slice(1));
      node(field, "dd", k === "telefone" ? formatPhone(v) : v);
    }
  }
  if (r.status === "APROVADA" &&
      ["entrada", "saida", "saída"].includes(r.tipo.toLowerCase())) {
    const entryMovement = r.tipo.toLowerCase() === "entrada";
    node(el, "h3", entryMovement ? "Conferência da entrada" : "Conferência da saída");
    for (const [step, entry] of Object.entries(r.confirmacoes)) {
      const title =
        step === "recepção"
          ? entryMovement ? "Recepção · registro de entrada" : "Recepção · conferência"
          : "Portaria · saída efetiva";
      const check = node(el, "div");
      check.className = "check";
      node(check, "b", title);
      node(
        check,
        "small",
        entry ? entry.nome + " · " + entry.quando : "Aguardando confirmação",
      );
    }
  }
  const send = async (acao, extra = {}) => {
    await api("pedidos/" + id, { acao, ...extra }, confirmsWrite);
    window.dispatchEvent(new Event("sisgece:changed"));
    const updates = await Promise.allSettled([list(listPage), detail(id)]);
    if (updates.some((result) => result.status === "rejected"))
      throw Error("Ação registrada, mas o painel não foi atualizado por completo. Busque a solicitação novamente.");
    $("aviso").textContent = "Ação registrada.";
  };
  const isExit = ["saida", "saída"].includes(r.tipo.toLowerCase());
  if (
    ["coordenação", "superusuário"].includes(user.perfil) &&
    (isExit || r.tipo.toLowerCase() === "entrada")
  ) {
    const note = node(
      node(el, "label", "Observação interna ou justificativa da correção"),
      "textarea",
    );
    note.maxLength = 2000;
    note.name = "nota";
    if (["PENDENTE", "RECEBIDA"].includes(r.status)) {
      node(
        el,
        "p",
        "Confira manualmente a identidade, os dados declarados e a autorização do responsável antes de decidir.",
      );
      const msg = node(
        node(
          el,
          "label",
          "Mensagem ao solicitante (motivo obrigatório na reprovação)",
        ),
        "textarea",
      );
      msg.maxLength = 2000;
      msg.name = "mensagem";
      for (const a of ["aprovar", "reprovar"])
        button(el, a, () => send(a, { nota: note.value, mensagem: msg.value }));
    } else {
      node(
        el,
        "p",
        isExit
          ? "Reabrir a análise invalida as duas confirmações. Corrigir a recepção também invalida a portaria."
          : "Reabrir a análise invalida a confirmação da entrada na recepção e devolve o pedido para PENDENTE.",
      );
      const actions = ["reabrir análise"];
      if ((isExit && r.etapa !== "aguardando") ||
          (!isExit && r.etapa === "entrada concluída"))
        actions.push("corrigir recepção");
      if (isExit && r.etapa === "saída concluída") actions.push("corrigir portaria");
      for (const a of actions)
        button(el, a, () => send(a, { nota: note.value }));
    }
  }
  if (r.status === "APROVADA" && (
    (user.perfil === "recepção" &&
      (isExit ? r.etapa === "aguardando" :
        r.tipo.toLowerCase() === "entrada" && r.etapa === "aguardando recepção")) ||
    (isExit && user.perfil === "portaria" && r.etapa === "recepção confirmada")
  )) {
    const box = node(
      node(
        el,
        "label",
        user.perfil === "recepção"
          ? isExit ? "Conferi a autorização de saída na recepção " :
            "Confirmo que a entrada foi registrada na recepção "
          : "Confirmo que o aluno deixou o campus ",
      ),
      "input",
    );
    box.type = "checkbox";
    const save = button(el, "Registrar confirmação", () => send(user.perfil));
    save.disabled = true;
    box.onchange = () => (save.disabled = !box.checked);
  }
  if (["coordenação", "superusuário"].includes(user.perfil)) {
    const section = node(el, "details");
    node(section, "summary", "Notificações pelo WhatsApp");
    const content = node(section, "div");
    section.ontoggle = async () => {
      if (!section.open) return;
      content.replaceChildren();
      try {
        const records = await api("pedidos/" + id + "/notificacoes");
        if (!records.itens.length) node(content, "p", "Nenhum envio registrado.");
        for (const record of records.itens) {
          node(content, "p", record.template_tipo + " · " + (record.descricao || record.estado) +
            " · tentativas: " + record.tentativas + (record.resultado ? " · " + record.resultado : ""));
        }
      } catch (_) { node(content, "p", "Não foi possível consultar os envios."); }
    };
  }
  node(el, "h3", "Histórico · horário de Fortaleza");
  const timeline = node(el, "ol");
  timeline.className = "timeline";
  for (const e of r.historico.itens) {
    const event = node(timeline, "li");
    node(event, "strong", e.acao);
    node(event, "small", [e.quando, e.autor].filter(Boolean).join(" · "));
    if (e.nota) node(event, "p", e.nota);
  }
  pager(el, page, r.historico.mais, (p) => detail(id, p));
  el.dataset.requestId = id;
  el.hidden = false;
  el.focus({preventScroll: true});
  el.scrollIntoView({block: "nearest"});
}
function roleHelp() {
  const descriptions = {
    "coordenação": "Analisa solicitações e decide sobre entradas e saídas.",
    "recepção": "Confere saídas aprovadas e registra a conclusão das entradas aprovadas.",
    "portaria": "Registra a saída após a conferência da recepção.",
    "superusuário": "Gerencia funcionários, permissões e análises."
  };
  $("ajuda-perfil").textContent = descriptions[$("conta").elements.perfil.value];
}
function editAccount(account) {
  const f = $("conta");
  f.reset();
  f.elements.id.value = account?.id || "";
  if (account) {
    for (const key of ["nome","usuario","perfil"]) f.elements[key].value = account[key];
  }
  f.elements.ativo.checked = account ? account.ativo : true;
  $("estado-conta").hidden = !account;
  f.elements.senha.required = !account;
  $("titulo-conta").textContent = account ? "Editar funcionário" : "Adicionar funcionário";
  $("rotulo-senha").textContent = account ? "Nova senha (opcional)" : "Senha de acesso";
  $("ajuda-senha").textContent = account ? "Deixe em branco para manter a senha atual." : "Use pelo menos 8 caracteres.";
  $("salvar").textContent = account ? "Salvar alterações" : "Criar conta";
  $("erro-conta").textContent = "";
  roleHelp();
  $("editor").showModal();
  f.elements.nome.focus();
}
async function accounts(page = 1) {
  const params = new URLSearchParams(fields($("buscar-equipe")));
  params.set("pagina",page);
  const r = await api("contas?"+params), el = $("contas");
  el.replaceChildren();
  if (!r.itens.length) node(el,"p","Nenhum funcionário encontrado.");
  for (const a of r.itens) {
    const line = node(el,"article");
    line.className = "person";
    const identity = node(line,"div");
    node(identity,"strong",a.nome);
    node(identity,"small",a.usuario);
    node(line,"span",a.perfil).className="role-name";
    node(line,"span",a.ativo ? "Ativo" : "Inativo").className="access-state "+(a.ativo?"enabled":"");
    button(line,"Editar",()=>editAccount(a)).setAttribute("aria-label","Editar "+a.nome);
  }
  pager(el,page,r.mais,accounts);
}
async function audit(page = 1) {
  const r = await api(
      "auditoria?pagina=" +
        page +
        "&" +
        new URLSearchParams(fields($("filtro-contas"))),
    ),
    el = $("audit");
  el.replaceChildren();
  if (!r.itens.length) node(el, "p", "Nenhum evento encontrado.");
  for (const e of r.itens)
    node(
      el,
      "article",
      [e.quando, e.nome, e.acao, e.nota].filter(Boolean).join(" · "),
    );
  pager(el, page, r.mais, audit);
}

async function requestHistory(page = 1) {
  const params = new URLSearchParams(fields($("buscar-historico")));
  params.set("pagina",page);
  const r = await api("historico?"+params), el = $("eventos-pedidos");
  el.replaceChildren();
  if (!r.itens.length) node(el,"p","Nenhum registro encontrado.");
  for (const e of r.itens) {
    const line = node(el,"article");
    node(line,"strong",e.aluno+" · "+e.tipo);
    node(line,"p",e.acao+(e.autor?" · "+e.autor:""));
    node(line,"small",e.quando+" · "+e.protocolo);
  }
  pager(el,page,r.mais,requestHistory);
}

let messageModels = [];
let selectedMessage = null;
let messagePreviewTimer = null;
let messagePreviewVersion = 0;

function insertMessageToken(token) {
  const input = $("mensagens-texto");
  const marker = "{" + token + "}";
  const start = input.selectionStart, end = input.selectionEnd;
  if (input.value.length - (end - start) + marker.length > input.maxLength) return;
  input.setRangeText(marker, start, end, "end");
  input.focus();
  updateMessageDirty();
  scheduleMessagePreview();
}
function updateMessageTokens() {
  const kind = selectedMessage;
  const allowed = new Set(["tipo", "data", "horario"]);
  if (kind === "aprovar") allowed.add("detalhes_solicitacao");
  if (kind === "recepção") allowed.add("detalhes_etapa");
  for (const control of document.querySelectorAll("[data-message-token]")) {
    control.hidden = !allowed.has(control.dataset.messageToken);
  }
}

function selectedMessageModel() {
  return messageModels.find(item => item.tipo === selectedMessage);
}
function messageIsDirty() {
  const item = selectedMessageModel();
  return Boolean(item && ($("mensagens-texto").value.trim() !== item.texto ||
    $("mensagens-ativo").checked !== item.ativo));
}
function updateMessageDirty() {
  if (!selectedMessageModel()) return;
  const enabled = $("mensagens-ativo").checked;
  $("mensagens-contador").textContent = $("mensagens-texto").value.length + " / 1500";
  $("mensagens-salvar").disabled = !messageIsDirty();
  $("mensagens-feedback").textContent = messageIsDirty() ? "Alterações ainda não salvas." : "";
  $("mensagens-situacao").textContent = enabled ? "Ativa" : "Desativada";
  $("mensagens-situacao").classList.toggle("message-pill-off", !enabled);
}
function drawMessageList() {
  const target = $("mensagens-lista");
  target.replaceChildren();
  for (const item of messageModels) {
    const entry = node(target, "button");
    entry.type = "button";
    entry.className = "message-event";
    entry.setAttribute("aria-pressed", String(item.tipo === selectedMessage));
    const main = node(entry, "span");
    node(main, "strong", item.titulo);
    node(main, "small", item.personalizado ? "Personalizada" : "Texto padrão");
    node(entry, "span", item.ativo ? "Ativa" : "Pausada").className =
      "message-event-state" + (item.ativo ? "" : " message-event-off");
    entry.onclick = () => {
      if (item.tipo === selectedMessage) return;
      if (messageIsDirty() && !window.confirm("Descartar alterações não salvas da mensagem?")) return;
      run(() => selectMessageModel(item.tipo));
    };
  }
}
async function selectMessageModel(type) {
  const item = messageModels.find(entry => entry.tipo === type);
  if (!item) return;
  selectedMessage = type;
  $("mensagens-titulo").textContent = item.titulo;
  updateMessageTokens();
  $("mensagens-texto").value = item.texto;
  $("mensagens-ativo").checked = item.ativo;
  $("mensagens-restaurar").disabled = !item.personalizado && item.ativo;
  $("mensagens-subtitulo").textContent =
    "Edite a mensagem inteira. As alterações valem para novos eventos; a fila mantém os textos anteriores.";
  drawMessageList();
  updateMessageDirty();
  scheduleMessagePreview();
  await loadMessageHistory(type);
}
async function loadMessageModels(type = selectedMessage) {
  const result = await api("notificacoes/modelos");
  messageModels = result.itens;
  await selectMessageModel(messageModels.some(i => i.tipo === type) ?
    type : messageModels[0]?.tipo);
}
function scheduleMessagePreview() {
  window.clearTimeout(messagePreviewTimer);
  const revision = ++messagePreviewVersion, type = selectedMessage;
  if (!type) return;
  $("mensagens-previsao-estado").textContent = "Atualizando prévia…";
  messagePreviewTimer = window.setTimeout(async () => {
    try {
      const response = await api("notificacoes/modelos/prever", {
        tipo: type, texto: $("mensagens-texto").value,
        movimentacao: $("mensagens-movimentacao").value,
      });
      if (revision !== messagePreviewVersion) return;
      $("mensagens-previsao").textContent = response.texto;
      $("mensagens-previsao-estado").textContent = "Prévia ilustrativa · não enviada";
    } catch (error) {
      if (revision !== messagePreviewVersion) return;
      $("mensagens-previsao").textContent = "Corrija o conteúdo para visualizar a mensagem.";
      $("mensagens-previsao-estado").textContent = error.message;
    }
  }, 300);
}
async function saveMessageModel() {
  const item = selectedMessageModel();
  if (!item || !messageIsDirty()) return;
  try {
    await api("notificacoes/modelos", {
      tipo: item.tipo, texto: $("mensagens-texto").value,
      ativo: $("mensagens-ativo").checked, versao: item.versao, acao: "salvar",
    }, confirmsWrite);
    await loadMessageModels(item.tipo);
    $("mensagens-feedback").textContent = "Mensagem salva. Novos eventos usarão esta configuração.";
  } catch (error) {
    $("mensagens-feedback").textContent = error.message;
    throw error;
  }
}
async function restoreMessageModel() {
  const item = selectedMessageModel();
  if (!item) return;
  try {
    await api("notificacoes/modelos", {tipo:item.tipo, versao:item.versao, acao:"restaurar"}, confirmsWrite);
    await loadMessageModels(item.tipo);
    $("mensagens-feedback").textContent = "Texto padrão restaurado e aviso reativado.";
  } catch (error) {
    $("mensagens-feedback").textContent = error.message;
    throw error;
  }
}
async function loadMessageHistory(type) {
  const target = $("mensagens-historico");
  target.replaceChildren();
  try {
    const result = await api("notificacoes/modelos/historico?tipo=" + encodeURIComponent(type));
    if (selectedMessage !== type) return;
    if (!result.itens.length) {
      node(target, "p", "Este aviso ainda utiliza a configuração original.");
      return;
    }
    for (const item of result.itens) {
      const details = node(target, "details");
      details.className = "message-history-entry";
      const summary = node(details, "summary");
      node(summary, "strong", "Versão " + item.versao);
      node(summary, "span", (item.acao === "restaurar" ? "Restaurada" : "Alterada") +
        " · " + (item.ativo ? "Ativa" : "Pausada"));
      node(details, "small", item.autor + " · " +
        new Date(item.quando).toLocaleString("pt-BR", {dateStyle:"short",timeStyle:"short"}) +
        (item.completa ? " · Texto integral" : " · Texto do formato anterior"));
      node(details, "pre", item.texto);
    }
  } catch (_) {
    if (selectedMessage === type) node(target, "p", "Não foi possível carregar o histórico.");
  }
}
