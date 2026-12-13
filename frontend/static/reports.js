window.addEventListener("sisgece:staff-ready", () => {
  const panel = $("gestao"), form = $("filtro");
  if (!panel || !["superusuário", "coordenação"].includes(user.perfil)) return;
  const labels = {
    recebidas: "Recebidas", pendentes: "Pendentes", aprovadas: "Aprovadas",
    reprovadas: "Reprovadas", concluidas: "Concluídas",
    recepcao: "Aguardando recepção", portaria: "Aguardando portaria",
  };
  const periods = {"1": "Hoje", "7": "Últimos 7 dias", "30": "Últimos 30 dias", "90": "Últimos 90 dias"};
  const heading = node(panel, "div");
  heading.className = "report-heading";
  node(heading, "h2", "Atendimento");
  const period = node(node(heading, "label", "Cadastro"), "select");
  period.add(new Option("Todo o histórico", ""));
  for (const [key, title] of Object.entries(periods)) period.add(new Option(title, key));
  period.value = "7";
  const refresh = node(heading, "button", "Atualizar indicadores");
  const exportLink = node(heading, "a", "Baixar CSV");
  const metrics = node(panel, "div");
  metrics.className = "report-metrics";
  const note = node(panel, "p");
  note.setAttribute("role", "status");
  const selected = node(form, "input");
  selected.type = "hidden";
  selected.name = "indicador";
  const days = node(form, "input");
  days.type = "hidden";
  days.name = "dias";
  const clear = node(form, "button");
  clear.type = "button";
  clear.hidden = true;
  function clearMetric() {
    selected.value = days.value = "";
    clear.hidden = true;
  }
  form.addEventListener("reset", clearMetric);
  clear.onclick = () => {
    if (pending) return;
    clearMetric();
    form.requestSubmit();
  };
  function openMetric(key) {
    if (pending) return;
    form.reset();
    selected.value = key;
    days.value = period.value;
    clear.textContent = "Remover filtro · " + labels[key] + " · " + period.selectedOptions[0].text;
    clear.hidden = false;
    form.requestSubmit();
    form.elements.q.focus();
  }
  const minutes = value => value == null ? "sem registros" : value.toLocaleString("pt-BR") + " min";
  let revision = 0;
  async function load() {
    const current = ++revision;
    period.disabled = refresh.disabled = true;
    exportLink.hidden = true;
    metrics.replaceChildren();
    note.textContent = "Carregando indicadores…";
    try {
      const url = "indicadores?dias=" + period.value;
      const data = await api(url);
      if (current !== revision) return;
      for (const [key, title] of Object.entries(labels)) {
        const item = node(metrics, "button");
        node(item, "strong", data[key].toLocaleString("pt-BR"));
        node(item, "span", title);
        item.onclick = () => openMetric(key);
      }
      note.textContent = "Tempo médio até a decisão vigente: " + minutes(data.media_min)
        + " · Maior espera por análise: " + minutes(data.espera_max_min)
        + ". Aprovadas incluem movimentações concluídas.";
      exportLink.href = "/api/" + url + "&formato=csv";
      exportLink.hidden = false;
    } catch (error) {
      if (current === revision) note.textContent = error.message;
    } finally {
      if (current === revision) period.disabled = refresh.disabled = false;
    }
  }
  window.addEventListener("sisgece:changed", load);
  period.onchange = refresh.onclick = load;
  load();
});
