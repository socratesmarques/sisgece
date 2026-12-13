"""Smoke de navegador em uma instalação exclusiva de testes com LOCAL_HTTP=1."""

import os
import re
import secrets
from playwright.sync_api import sync_playwright, expect

url = os.getenv("TEST_URL", "http://127.0.0.1:8004")

def check_footer(page):
    footer = page.get_by_role("contentinfo")
    expect(footer).to_be_visible()
    expect(footer).to_have_css("background-image", "none")
    expect(footer).to_have_css("background-color", "rgb(16, 47, 45)")
    expect(footer.locator(".site-footer__brand img")).to_be_visible()
    expect(footer.locator(".site-footer__bottom a")).to_have_count(4)
    expect(footer.get_by_role("button", name="Efeito de neve")).to_have_count(0)
    expect(page.locator(".snowfall")).to_have_count(0)
    assert footer.evaluate("el => el.scrollWidth <= el.clientWidth"), "Rodapé com rolagem horizontal"


def check_mascot(page):
    mascot = page.locator(".lsd-onda-com-robo")
    expect(mascot).to_have_attribute("aria-hidden", "true")
    expect(mascot).to_have_css("pointer-events", "none")
    mascot.scroll_into_view_if_needed()

    eye = mascot.locator("[data-robo-olho]").first
    resting = "translate(0.00 -4.00)"
    # A rolagem pode trazer o mascote para a área visível com o ponteiro já ativo.
    page.mouse.move(10, 100)
    expect(eye).to_have_attribute("transform", re.compile(r"^translate\(-"))
    page.mouse.move(page.viewport_size["width"] - 10, 100)
    expect(eye).to_have_attribute("transform", re.compile(r"^translate\((?!0\.00 )\d+\.\d{2} "))

    page.emulate_media(reduced_motion="reduce")
    expect(eye).to_have_attribute("transform", resting)
    page.emulate_media(reduced_motion="no-preference")


def check_input_formatting(page):
    form = page.locator("#pedido")
    form.locator("[name=origem]").select_option("Responsável")
    cpf = form.locator("[name=cpf]")
    phone = form.locator("[name=telefone]")
    relationship = form.locator("[name=parentesco]")

    expect(cpf).to_have_attribute("inputmode", "numeric")
    cpf.press_sequentially("12345678901")
    expect(cpf).to_have_value("123.456.789-01")
    cpf.fill("123.456.789-01")
    expect(cpf).to_have_value("123.456.789-01")
    cpf.evaluate("el => el.setSelectionRange(4, 4)")
    cpf.press("Backspace")
    expect(cpf).to_have_value("124.567.890-1")
    cpf.fill("12345678901")
    cpf.evaluate("el => el.setSelectionRange(3, 3)")
    cpf.press("Delete")
    expect(cpf).to_have_value("123.567.890-1")
    cpf.fill("12345678901")
    cpf.evaluate("el => el.setSelectionRange(4, 7)")
    cpf.press_sequentially("987")
    expect(cpf).to_have_value("123.987.789-01")
    cpf.fill("12345")
    assert not cpf.evaluate("el => el.checkValidity()")
    cpf.fill("")
    expect(cpf).to_have_value("")

    for raw, formatted in (
        ("8533334444", "(85) 3333-4444"),
        ("85912345678", "(85) 91234-5678"),
        ("(85) 91234-5678", "(85) 91234-5678"),
        ("+5585912345678", "+55 (85) 91234-5678"),
        ("558533334444", "+55 (85) 3333-4444"),
        ("55912345678", "(55) 91234-5678"),
        ("+14155552671", "+14155552671"),
    ):
        phone.fill(raw)
        expect(phone).to_have_value(formatted)
        assert phone.evaluate("el => el.checkValidity()")
    phone.fill("")
    phone.press_sequentially("85912345678")
    expect(phone).to_have_value("(85) 91234-5678")
    phone.evaluate("el => el.setSelectionRange(11, 11)")
    phone.press("Backspace")
    expect(phone).to_have_value("(85) 9123-5678")
    phone.fill("85912345678")
    phone.evaluate("el => el.setSelectionRange(10, 10)")
    phone.press("Delete")
    expect(phone).to_have_value("(85) 9123-4678")
    phone.fill("85912")
    assert not phone.evaluate("el => el.checkValidity()")
    phone.fill("85912345678")
    assert phone.evaluate("el => el.checkValidity()")
    phone.press("Control+a")
    phone.press("Backspace")
    expect(phone).to_have_value("")

    expect(relationship).to_have_value("")
    assert not relationship.evaluate("el => el.checkValidity()")
    assert relationship.locator("option").all_text_contents() == [
        "Selecione o parentesco", "Mãe", "Pai", "Avó", "Avô", "Irmã", "Irmão",
        "Tia", "Tio", "Responsável legal", "Outro",
    ]
    for option in ("Mãe", "Pai", "Responsável legal", "Outro"):
        relationship.select_option(option)
        expect(relationship).to_have_value(option)
        assert relationship.evaluate("el => el.checkValidity()")
    form.locator("[name=origem]").select_option("Aluno")
    expect(relationship).to_be_disabled()
    form.locator("[name=origem]").select_option("Responsável")


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL") or None, executable_path=os.getenv("BROWSER_EXECUTABLE") or None)
    for width, role in [(1280, "Aluno"), (390, "Responsável")]:
        page = browser.new_page(viewport={"width": width, "height": 844})
        page.add_init_script("Object.defineProperty(crypto, 'randomUUID', {value: undefined})")
        page.goto(url)
        check_mascot(page)
        check_footer(page)
        scripts = page.locator("script[src]").evaluate_all("nodes => nodes.map(el => new URL(el.src).pathname)")
        assert scripts == ["/static/shared.js", "/static/public.js", "/static/mascote.js"], scripts
        expect(page.locator("#notificacoes")).to_have_count(0)
        # Hero logo must decode successfully on desktop and mobile without third-party requests.
        logo = page.locator(".ifce-identity img")
        expect(logo).to_be_visible()
        assert logo.evaluate("el => el.complete && el.naturalWidth === 768 && el.naturalHeight === 765"), "Marca IFCE não carregou"
        assert logo.get_attribute("src").startswith("/static/img/ifce-logo."), "Marca IFCE ainda depende de servidor externo"
        form = page.locator("#pedido")
        check_input_formatting(page)
        form.locator("[name=origem]").select_option(role)
        values = dict(
            aluno="Teste navegador",
            responsavel="Responsável fictício",
            matricula="TEST-"+secrets.token_hex(5),
            telefone="85999999999",
            data="2030-01-21",
            hora="15:00",
            justificativa="Validação do navegador",
        )
        if role == "Responsável":
            values.update(cpf="12345678901", parentesco="Mãe")
        for k, v in values.items():
            if k == "parentesco":
                form.locator(f"[name={k}]").select_option(v)
            else:
                form.locator(f"[name={k}]").fill(v)
        with page.expect_response(lambda response: response.url.endswith("/api/solicitar") and response.request.method == "POST") as submitted:
            form.get_by_role("button").click()
        assert submitted.value.status == 201
        assert submitted.value.json()["ok"] is True
        receipt = page.locator("#recibo")
        expect(receipt).to_contain_text("Solicitação enviada com sucesso!")
        expect(page.locator("#copiar")).to_have_count(0)
        expect(page.locator("#whatsapp-status")).to_have_count(0)
        expect(page.locator("#revisao p")).to_be_empty()
        expect(form.locator("[name=telefone]")).to_have_value("")
        expect(form.locator("[name=cpf]")).to_have_value("")
        expect(form.locator("[name=parentesco]")).to_have_value("")
        expect(page.locator("#familia")).to_be_hidden()
        payload = submitted.value.json()
        assert set(payload) == {"ok", "consulta", "protocolo"}
        expect(receipt).to_contain_text(payload["protocolo"])
        expect(receipt.locator("#chave-consulta")).to_have_text(payload["consulta"])
        receipt.get_by_role("button", name="Fechar comprovante").click()
        expect(receipt).to_be_empty()
        lookup = page.locator("#consulta-pedido")
        expect(lookup).to_have_attribute("method", "post")
        for key, expected in ((payload["protocolo"], 404), (payload["consulta"], 200)):
            lookup.locator("[name=consulta]").fill(key)
            with page.expect_response(lambda r: r.url.endswith("/api/acompanhar")) as request:
                lookup.get_by_role("button").click()
            assert request.value.request.method == "POST"
            assert key not in page.url
            assert request.value.status == expected
        assert request.value.json() == {"tipo": "Saída", "status": "PENDENTE", "etapa": "aguardando"}
        expect(page.locator("#andamento")).to_contain_text("Em análise")
        expect(lookup.locator("[name=consulta]")).to_be_empty()
        expect(page.locator("#pedido-status")).to_be_empty()
        expect(form.locator("#enviar-pedido")).to_be_enabled()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if width == 390:
            button = form.locator("#enviar-pedido")
            assert button.evaluate(
                "el => Math.abs(el.getBoundingClientRect().width - el.form.getBoundingClientRect().width) < 2"
            ), "Botão de envio não ocupa a largura do formulário no celular"

            # Teste isolado: mantém a resposta pendente para checar feedback e evitar envio duplicado.
            page.evaluate("""() => {
                const originalFetch = window.fetch.bind(window);
                window.fetch = (resource, options) => {
                    if (resource === "/api/solicitar") {
                        return new Promise(resolve => { window.resolveSolicitacaoTeste = resolve; });
                    }
                    return originalFetch(resource, options);
                };
            }""")
            form.locator("[name=origem]").select_option("Responsável")
            for key, value in values.items():
                if key == "parentesco":
                    form.locator(f"[name={key}]").select_option(value)
                else:
                    form.locator(f"[name={key}]").fill(value)
            button.click()
            expect(button).to_be_disabled()
            expect(button).to_have_text("Enviando solicitação…")
            expect(form).to_have_attribute("aria-busy", "true")
            status = page.locator("#pedido-status")
            expect(status).to_have_text("Enviando solicitação…")
            page.evaluate("""() => window.resolveSolicitacaoTeste({
                ok: false,
                status: 400,
                json: async () => ({erro: "Serviço temporariamente indisponível."})
            })""")
            expect(status).to_contain_text("Serviço temporariamente indisponível.")
            expect(status).to_have_attribute("data-state", "error")
            expect(status).to_be_focused()
            expect(button).to_be_enabled()
            expect(button).to_have_text("Enviar solicitação")
            assert form.get_attribute("aria-busy") is None
            expect(form.locator("[name=aluno]")).to_have_value(values["aluno"])
            expect(page.locator("#recibo")).to_be_empty()
        page.close()
    browser.close()
    print("Máscaras de CPF/telefone, parentesco, envio e acompanhamento aprovados em 1280 e 390 px.")


# A instalação usada aqui deve ser exclusiva de testes: criamos contas reais no banco.
import secrets
import psycopg
from werkzeug.security import generate_password_hash
from playwright.sync_api import sync_playwright, expect

suffix = secrets.token_hex(6)
password = secrets.token_urlsafe()
roles = ("coordenação", "recepção", "portaria")
with psycopg.connect() as db:
    for role in roles:
        db.execute(
            "INSERT INTO administradores(nome,usuario,senha_hash,perfil) VALUES (%s,%s,%s,%s)",
            (
                role,
                str(roles.index(role)) + suffix,
                generate_password_hash(password),
                role,
            ),
        )

def sign_in(page, username):
    page.get_by_label("Usuário", exact=True).fill(username)
    page.get_by_label("Senha", exact=True).fill(password)
    expect(page.locator("#aviso")).to_be_empty()
    page.get_by_role("button", name="Entrar", exact=True).click()
    expect(page.locator("#painel")).to_be_visible()
    expect(page.locator("#aviso")).to_be_empty()


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL") or None, executable_path=os.getenv("BROWSER_EXECUTABLE") or None)
    for width, role in zip((1280, 390, 390), roles):
        page = browser.new_page(viewport={"width": width, "height": 844})
        page.goto(url + "/equipe")
        check_footer(page)
        scripts = page.locator("script[src]").evaluate_all("nodes => nodes.map(el => new URL(el.src).pathname)")
        assert scripts == ["/static/shared.js", "/static/staff.js", "/static/push.js", "/static/reports.js"], scripts
        sign_in(page, str(roles.index(role)) + suffix)
        page.locator("#filtro [name=q]").fill(values["matricula"])
        page.get_by_role("button", name="Buscar solicitações").click()
        expect(page.locator("#aviso")).to_be_empty()
        details_button = page.get_by_role("button", name="Abrir detalhes")
        expect(details_button).to_have_count(1)
        details_button.click()
        if role == "coordenação":
            expect(page.locator("#detalhe")).to_contain_text("(85) 99999-9999")
            expect(page.locator("#detalhe")).to_contain_text("123.456.789-01")
            expect(page.locator("#detalhe")).to_contain_text("Mãe")
            page.get_by_role("button", name="aprovar", exact=True).click()
        else:
            page.locator("#detalhe input[type=checkbox]").check()
            page.get_by_role("button", name="Registrar confirmação").click()
        expect(page.locator("#aviso")).to_have_text("Ação registrada.")
        if role == "portaria":
            expect(page.locator("#detalhe")).to_contain_text("saída concluída")
        page.close()
    browser.close()
print("Aprovação, recepção e portaria verificadas na interface.")

# Regressão: entradas precisam aceitar decisões nos dois perfis de análise.
# Os dados abaixo são fictícios e pertencem apenas à instalação de testes.
with psycopg.connect() as db:
    db.execute(
        "INSERT INTO administradores(nome,usuario,senha_hash,perfil) VALUES (%s,%s,%s,%s)",
        ("Superusuário de teste", "admin" + suffix, generate_password_hash(password), "superusuário"),
    )


def assert_responsive(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Rolagem horizontal inesperada"


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL") or None, executable_path=os.getenv("BROWSER_EXECUTABLE") or None)
    errors = []
    def new_page(**options):
        page = browser.new_page(**options)
        page.on("pageerror", lambda error: errors.append(str(error)))
        return page
    for role, username, width in (("coordenação", "0" + suffix, 1280), ("superusuário", "admin" + suffix, 390)):
        staff = new_page(viewport={"width": width, "height": 844})
        staff.goto(url + "/equipe")
        sign_in(staff, username)
        if role == "superusuário":
            staff.get_by_role("button", name="Mensagens automáticas").click()
            expect(staff.locator("#mensagens-painel")).to_be_visible()
            expect(staff.locator("#mensagens-lista .message-event")).to_have_count(8)
            expect(staff.locator("#mensagens-titulo")).to_have_text("Solicitação recebida")
            staff.locator("#mensagens-texto").fill("Acompanhamento do pedido de {tipo}, em {data}, às {horario}.")
            expect(staff.locator("#mensagens-previsao")).to_contain_text("21/01/2030")
            expect(staff.locator("#mensagens-previsao")).to_contain_text("14:30")
            staff.get_by_role("button", name="Salvar alterações").click()
            expect(staff.locator("#mensagens-feedback")).to_contain_text("Mensagem salva")
            expect(staff.locator("#mensagens-historico .message-history-entry")).to_have_count(1)
            staff.once("dialog", lambda dialog: dialog.accept())
            staff.get_by_role("button", name="Restaurar padrão").click()
            expect(staff.locator("#mensagens-feedback")).to_contain_text("Texto padrão restaurado")
            expect(staff.locator("#mensagens-historico .message-history-entry")).to_have_count(2)
            staff.get_by_role("button", name="Solicitações", exact=True).click()
        else:
            expect(staff.get_by_role("button", name="Mensagens automáticas")).to_be_hidden()
        for action, expected in (("aprovar", "APROVADA"), ("reprovar", "REPROVADA")):
            public = new_page(viewport={"width": width, "height": 844})
            public.goto(url)
            public.wait_for_load_state("networkidle")
            form = public.locator("#pedido")
            expect(public.locator(".guide")).to_be_visible()  # Saída
            form.get_by_role("radio", name="Entrada", exact=True).check()
            expect(public.locator(".guide")).to_be_visible()  # Entrada
            entry = dict(values, aluno="Aluno " + "L" * 194, matricula="ENTRADA-" + secrets.token_hex(5), justificativa="Atendimento de teste no campus")
            for key, value in entry.items():
                if key not in ("cpf", "parentesco"):
                    form.locator(f"[name={key}]").fill(value)
            with public.expect_response(lambda response: response.url.endswith("/api/solicitar") and response.request.method == "POST") as submitted:
                form.get_by_role("button", name="Enviar solicitação").click()
            expect(public.locator("#recibo")).to_contain_text("O pedido será analisado")
            assert submitted.value.status == 201
            assert submitted.value.json()["ok"] is True
            staff.locator("#filtro [name=q]").fill(entry["matricula"])
            records = staff.locator("#lista .record")
            expect(records.first).to_be_visible()
            visible_records = records.all_text_contents()
            assert visible_records

            def unavailable_search(route):
                route.fulfill(status=502, content_type="text/html", body="<h1>Bad Gateway</h1>")

            def invalid_search(route):
                route.fulfill(status=200, json={"itens": [None], "mais": False})

            search_url = "**/api/pedidos?*"
            search_button = staff.get_by_role("button", name="Buscar solicitações")
            for handler, message in (
                (unavailable_search, "O servidor está indisponível. Tente novamente em instantes."),
                (invalid_search, "O servidor respondeu de forma inesperada. Tente novamente em instantes."),
            ):
                staff.route(search_url, handler)
                search_button.click()
                expect(staff.locator("#aviso")).to_have_text(message)
                expect(records).to_have_text(visible_records)
                staff.unroute(search_url, handler)
            staff.evaluate("""() => {
                const originalFetch = window.fetch.bind(window);
                const gate = new Promise(resolve => { window.releaseList = resolve; });
                window.fetch = async (...args) => {
                    if (String(args[0]).startsWith('/api/pedidos?')) await gate;
                    return originalFetch(...args);
                };
            }""")
            search_button.click()
            expect(staff.locator("#aviso")).to_have_text("Aguarde…")
            expect(records).to_have_text(visible_records)
            expect(records.first.get_by_role("button", name="Abrir detalhes")).to_be_disabled()
            staff.evaluate('window.releaseList()')
            expect(records).to_have_count(1)
            expect(staff.locator("#aviso")).to_be_empty()
            # Não exibir ações de outro pedido enquanto os detalhes novos carregam.
            staff.evaluate("""() => {
                const originalFetch = window.fetch.bind(window);
                const gate = new Promise(resolve => { window.releaseDetails = resolve; });
                window.fetch = async (...args) => {
                    if (String(args[0]).startsWith('/api/pedidos/') && !args[1]?.method) await gate;
                    return originalFetch(...args);
                };
            }""")
            staff.get_by_role("button", name="Abrir detalhes").click()
            detail = staff.locator("#detalhe")
            expect(detail).to_be_hidden()
            staff.evaluate('window.releaseDetails()')
            expect(detail.get_by_role("button", name="aprovar", exact=True)).to_be_visible()
            if expected == "REPROVADA":
                detail.get_by_role("button", name=action, exact=True).click()
                expect(staff.locator("#aviso")).to_have_text("Campo inválido: mensagem")
                expect(detail.get_by_role("button", name="aprovar", exact=True)).to_be_visible()
            detail.locator("[name=mensagem]").fill("Orientação pública de teste")
            detail.locator("[name=nota]").fill("NOTA INTERNA RESERVADA")
            if action == "aprovar":
                staff.route(search_url, unavailable_search)
            with staff.expect_response(lambda r: "/api/indicadores?" in r.url):
                detail.get_by_role("button", name=action, exact=True).click()
            if action == "aprovar":
                expect(staff.locator("#aviso")).to_have_text(
                    "Ação registrada, mas o painel não foi atualizado por completo. "
                    "Busque a solicitação novamente."
                )
                staff.unroute(search_url, unavailable_search)
                expect(records).to_contain_text(["PENDENTE"])
                expect(detail.get_by_role("button", name="aprovar", exact=True)).to_have_count(0)
            else:
                expect(staff.locator("#aviso")).to_have_text("Ação registrada.")
            expect(detail).to_contain_text(expected)
            expect(detail.get_by_role("button", name="corrigir recepção")).to_have_count(0)
            expect(detail.get_by_role("button", name="corrigir portaria")).to_have_count(0)
            expect(detail.locator(".facts")).to_contain_text("Orientação pública de teste")
            assert_responsive(public)
            assert_responsive(staff)
            if action == "aprovar":
                # Entrada aprovada aparece para a recepção, mas não exige portaria.
                reception = new_page(viewport={"width": width, "height": 844})
                reception.goto(url + "/equipe")
                sign_in(reception, "1" + suffix)
                reception.locator("#filtro [name=q]").fill(entry["matricula"])
                reception.get_by_role("button", name="Buscar solicitações").click()
                expect(reception.locator("#aviso")).to_be_empty()
                expect(reception.locator("#lista .record")).to_have_count(1)
                expect(reception.get_by_role("button", name="Excluir solicitação")).to_have_count(0)
                reception.get_by_role("button", name="Abrir detalhes").click()
                entry_detail = reception.locator("#detalhe")
                expect(entry_detail).to_contain_text("Conferência da entrada")
                expect(entry_detail).to_contain_text("Recepção · registro de entrada")
                expect(entry_detail).not_to_contain_text("Portaria · saída efetiva")
                entry_detail.locator("input[type=checkbox]").check()
                entry_detail.get_by_role("button", name="Registrar confirmação").click()
                expect(entry_detail).to_contain_text("entrada concluída")
                reception.close()
                search_button.click()
                expect(staff.locator("#aviso")).to_be_empty()
                staff.get_by_role("button", name="Abrir detalhes").click()
                expect(detail).to_contain_text("entrada concluída")
            detail.locator("[name=nota]").fill("Revisar dados de teste")
            detail.get_by_role("button", name="reabrir análise", exact=True).click()
            expect(detail.get_by_role("button", name="aprovar", exact=True)).to_be_visible()
            expect(detail).to_contain_text("PENDENTE")
            expect(detail.locator(".facts")).not_to_contain_text("Orientação pública de teste")
            expect(detail.locator(".timeline li").filter(has_text="Orientação pública de teste")).to_have_count(1)
            if action == "reprovar":
                remove = records.get_by_role("button", name="Excluir solicitação")
                confirmation = staff.get_by_role("dialog", name="Excluir solicitação?")
                remove.click()
                expect(confirmation.get_by_role("button", name="Cancelar")).to_be_focused()
                expect(confirmation).to_contain_text(entry["aluno"])
                assert_responsive(staff)
                confirmation.get_by_role("button", name="Cancelar").click()
                expect(confirmation).to_be_hidden()
                expect(records).to_have_count(1)
                expect(detail).to_contain_text("PENDENTE")
                remove.click()
                confirm = confirmation.get_by_role("button", name="Confirmar exclusão")
                delete_url = "**/api/pedidos/*/excluir"

                def unavailable_deletion(route):
                    route.fulfill(status=503)

                staff.route(delete_url, unavailable_deletion)
                confirm.click()
                expect(confirmation.get_by_role("alert")).to_contain_text("confirmar a exclusão")
                expect(records).to_have_count(1)
                staff.unroute(delete_url, unavailable_deletion)
                confirm.click()
                expect(confirmation).to_be_hidden()
                expect(staff.locator("#aviso")).to_have_text("Solicitação excluída.")
                expect(records).to_have_count(0)
                expect(detail).to_be_hidden()
            public.close()
        # O layout anterior tem uma limitação conhecida de largura em 320 px.
        for width in (390, 768, 1024, 1440):
            staff.set_viewport_size({"width": width, "height": 900})
            assert_responsive(staff)
            staff.get_by_role("button", name="Histórico", exact=True).click()
            expect(staff.locator("#historico-pedidos")).to_be_visible()
            assert_responsive(staff)
            staff.get_by_role("button", name="Solicitações", exact=True).click()
            if role == "superusuário":
                staff.get_by_role("button", name="Funcionários", exact=True).click()
                expect(staff.locator("#admin")).to_be_visible()
                assert_responsive(staff)
                staff.get_by_role("button", name="Adicionar funcionário").click()
                expect(staff.locator("#editor")).to_be_visible()
                assert_responsive(staff)
                assert staff.locator("#editor").evaluate("el => el.scrollWidth <= el.clientWidth"), "Conteúdo do diálogo excede a largura"
                staff.keyboard.press("Escape")
                expect(staff.locator("#editor")).not_to_be_visible()
                staff.get_by_role("button", name="Solicitações", exact=True).click()
        if role == "superusuário":
            # Regressão: trocar de seção enquanto o histórico ainda está carregando.
            staff.evaluate("""() => {
                const originalFetch = window.fetch.bind(window);
                const waitHistory = new Promise(resolve => {
                    window.releaseHistoryNavigationTest = resolve;
                });
                window.fetch = (...args) => {
                    if (String(args[0]).startsWith("/api/historico?"))
                        return waitHistory.then(() => originalFetch(...args));
                    return originalFetch(...args);
                };
            }""")
            staff.get_by_role("button", name="Histórico", exact=True).click()
            expect(staff.locator("#historico-pedidos")).to_be_visible()
            staff.get_by_role("button", name="Funcionários", exact=True).click()
            expect(staff.locator("#admin")).to_be_visible()
            expect(staff.locator("#ver-equipe")).to_have_attribute("aria-pressed", "true")
            staff.evaluate("window.releaseHistoryNavigationTest()")
            expect(staff.locator("#admin")).to_be_visible()
        staff.context.clear_cookies()
        staff.evaluate("window.dispatchEvent(new Event('sisgece:push-open'))")
        expect(staff.locator("#entrada")).to_be_visible(timeout=20000)
        expect(staff.locator("#painel")).to_be_hidden()
        staff.close()
    for width in (390, 768, 1024, 1440):
        page = new_page(viewport={"width": width, "height": 900})
        page.goto(url)
        page.wait_for_load_state("networkidle")
        assert_responsive(page)
        page.keyboard.press("Tab")
        expect(page.locator(".skip")).to_be_focused()
        page.keyboard.press("Enter")
        assert page.evaluate("location.hash") == "#principal"
        page.locator("#pedido [name=origem]").select_option("Responsável")
        expect(page.locator("#familia")).to_be_visible()
        assert_responsive(page)
        page.goto(url + "/equipe")
        page.wait_for_load_state("networkidle")
        expect(page.locator("#entrada")).to_be_visible()
        assert_responsive(page)
        page.close()
    assert not errors, errors
    browser.close()
print("Entradas: aprovação, recusa e reabertura verificadas para coordenação e superusuário.")
print("Responsividade: página pública, login, painel, detalhes, histórico, funcionários e diálogo em 390, 768, 1024 e 1440 px.")
