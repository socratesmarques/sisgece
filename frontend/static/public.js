if ($("pedido")) {
  const form = $("pedido");
  form.origem.onchange = () => {
    $("familia").hidden = $("familia").disabled =
      form.origem.value !== "Responsável";
  };
  maskInput(form.cpf, formatCpf);
  maskInput(form.telefone, formatPhone, (value) => {
    const digits = value.replace(/\D/g, "");
    const valid = value.startsWith("+55")
      ? [12, 13].includes(digits.length)
      : value.startsWith("+") ? digits.length >= 10 && digits.length <= 15
        : [10, 11].includes(digits.length);
    form.telefone.setCustomValidity(
      !value || valid ? "" : "Informe o telefone completo com DDD.",
    );
  });
  form.onreset = () => {
    form.telefone.setCustomValidity("");
    review.hidden = true;
    review.querySelector("p").textContent = "";
  };
  const review = $("revisao");
  form.addEventListener("input", () => {
    const { tipo, aluno, data, hora, telefone } = fields(form);
    review.hidden = !data || !hora || !aluno;
    review.querySelector("p").textContent = [
      tipo + " de " + aluno, data.split("-").reverse().join("/") + " às " + hora, telefone
    ].filter(Boolean).join(" · ");
  });
  let attempt;
  bind("pedido", async (body) => {
    const permission = form.elements.whatsapp_consent;
    body.whatsapp_consent = !!permission?.checked;
    if (permission?.checked) body.whatsapp_consent_version = permission.dataset.version;
    const snapshot = JSON.stringify(body);
    if (attempt?.snapshot !== snapshot) {
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      bytes[6] = (bytes[6] & 15) | 64;
      bytes[8] = (bytes[8] & 63) | 128;
      const key = Array.from(bytes, (b,i) =>
        ([4,6,8,10].includes(i) ? "-" : "") + b.toString(16).padStart(2,"0")).join("");
      attempt = {snapshot, key};
    }
    body.idempotencia = attempt.key;
    const submit = $("enviar-pedido");
    const status = $("pedido-status");
    submit.disabled = true;
    submit.textContent = "Enviando solicitação…";
    form.setAttribute("aria-busy", "true");
    status.dataset.state = "loading";
    status.textContent = "Enviando solicitação…";
    $("recibo").textContent = "";
    try {
      const result = await api("solicitar", body, (data) => confirmsWrite(data)
        && typeof data.protocolo === "string" && typeof data.consulta === "string");
      attempt = null;
      const receipt = $("recibo");
      node(receipt, "h3", "Solicitação enviada com sucesso!");
      node(receipt, "p", "O pedido será analisado pela coordenação. Aguarde a autorização.");
      node(receipt, "strong", "Protocolo " + result.protocolo);
      node(receipt, "p", "Guarde a chave privada abaixo para acompanhar este pedido. Ela só aparece uma vez. Não a compartilhe.");
      node(receipt, "code", result.consulta).id = "chave-consulta";
      const copy = node(receipt, "button", "Copiar chave privada");
      copy.type = "button";
      copy.onclick = async () => {
        try {
          await navigator.clipboard.writeText(result.consulta);
          copy.textContent = "Chave copiada";
        } catch {
          copy.textContent = "Selecione e copie a chave acima";
        }
      };
      const close = node(receipt, "button", "Fechar comprovante");
      close.type = "button";
      close.className = "secondary";
      close.onclick = () => {
        clearReceipt();
        form.elements.origem.focus();
      };
      status.textContent = "";
      delete status.dataset.state;
      form.reset();
      form.origem.onchange();
      $("recibo").focus();
    } catch (error) {
      status.dataset.state = "error";
      status.textContent = error.message || "Não foi possível enviar a solicitação.";
      status.focus();
    } finally {
      submit.disabled = false;
      submit.textContent = "Enviar solicitação";
      form.removeAttribute("aria-busy");
    }
  });
}

bind("consulta-pedido", async ({consulta}) => {
  const output = $("andamento");
  output.textContent = "Consultando…";
  try {
    const {tipo, status, etapa} = await api("acompanhar", {consulta: consulta.trim()},
      (data) => typeof data.status === "string" && typeof data.tipo === "string");
    const decision = {
      APROVADA: "Aprovada", REPROVADA: "Reprovada", PENDENTE: "Em análise", RECEBIDA: "Recebida"
    }[status] || status;
    const stage = {
      aguardando: "Aguardando recepção",
      "recepção confirmada": "Aguardando portaria"
    }[etapa] || etapa;
    output.textContent = [tipo, decision, status === "APROVADA" && stage].filter(Boolean).join(" · ");
  } catch (error) {
    output.textContent = error.message;
  }
  $("consulta-pedido").reset();
  output.focus();
});
window.addEventListener("pagehide", () => {
  $("pedido").reset();
  clearReceipt();
});
function clearReceipt() {
  $("recibo").replaceChildren();
  $("andamento").textContent = "";
  $("consulta-pedido").reset();
}
